from __future__ import annotations

import io
import itertools
import json
import urllib.request
from pathlib import Path

import pytest

from simulation.feerates import (
    FEERATES_CSV,
    MEMPOOL_FEE_RATES_URL,
    FeeRatePoint,
    fetch_mempool_fee_rates,
    load_feerates,
    parse_mempool_fee_rates,
    write_feerates,
)


def _row(timestamp: int, height: int, median: int) -> dict[str, int]:
    return {
        "avgHeight": height,
        "timestamp": timestamp,
        "avgFee_0": 1,
        "avgFee_10": median - 1,
        "avgFee_25": median,
        "avgFee_50": median,
        "avgFee_75": median,
        "avgFee_90": median + 5,
        "avgFee_100": 1_000,
    }


def test_parse_keeps_three_percentiles_oldest_first() -> None:
    points = parse_mempool_fee_rates([_row(200, 20, 8), _row(100, 10, 3)])

    assert points == [
        FeeRatePoint(timestamp=100, avg_height=10, p10=2, p50=3, p90=8),
        FeeRatePoint(timestamp=200, avg_height=20, p10=7, p50=8, p90=13),
    ]


def test_write_then_load_round_trips_and_is_idempotent(tmp_path: Path) -> None:
    points = parse_mempool_fee_rates([_row(100, 10, 3), _row(200, 20, 8)])
    path = tmp_path / "data" / "feerates.csv"

    write_feerates(points, path)
    first = path.read_bytes()
    write_feerates(points, path)

    assert path.read_bytes() == first
    assert load_feerates(path) == points


def test_the_saved_history_covers_three_years_in_order() -> None:
    points = load_feerates(FEERATES_CSV)

    assert len(points) > 1_000
    assert all(a.timestamp < b.timestamp for a, b in itertools.pairwise(points))
    assert points[-1].timestamp - points[0].timestamp > 3 * 364 * 24 * 3600
    assert all(0 <= p.p10 <= p.p50 <= p.p90 for p in points)


def test_fetch_requests_the_api_and_parses_its_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[urllib.request.Request, float]] = []
    body = json.dumps([_row(200, 20, 8), _row(100, 10, 3)]).encode()

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        calls.append((request, timeout))
        return io.BytesIO(body)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    points = fetch_mempool_fee_rates()

    [(request, timeout)] = calls
    assert request.full_url == MEMPOOL_FEE_RATES_URL
    assert request.get_header("User-agent") == "bitcoin-utxo-lp-simulation"
    assert timeout == 60
    assert [p.timestamp for p in points] == [100, 200]
    assert points[1].p50 == 8
