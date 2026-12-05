"""
Historical fee rates for the simulator.

`python -m simulation.feerates` fetches the block fee rate percentiles of the
last three years from the mempool.space public API and writes them to
FEERATES_CSV. Runs read only that file, so they are reproducible and offline.
"""

from __future__ import annotations

import csv
import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MEMPOOL_FEE_RATES_URL = "https://mempool.space/api/v1/mining/blocks/fee-rates/3y"
FEERATES_CSV = Path(__file__).parent / "data" / "feerates_3y.csv"
_FIELDS = ("timestamp", "avg_height", "p10", "p50", "p90")
# mempool.space asks automated clients to name themselves.
_USER_AGENT = "bitcoin-utxo-lp-simulation"


@dataclass(frozen=True, slots=True)
class FeeRatePoint:
    """Fee rate percentiles, in sat/vB, of the blocks around one height."""

    timestamp: int
    avg_height: int
    p10: int
    p50: int
    p90: int


def parse_mempool_fee_rates(payload: list[dict[str, Any]]) -> list[FeeRatePoint]:
    """The API's rows, oldest first; avgFee_N is the Nth percentile."""
    points = [
        FeeRatePoint(
            timestamp=int(row["timestamp"]),
            avg_height=int(row["avgHeight"]),
            p10=int(row["avgFee_10"]),
            p50=int(row["avgFee_50"]),
            p90=int(row["avgFee_90"]),
        )
        for row in payload
    ]
    return sorted(points, key=lambda p: p.timestamp)


def write_feerates(points: list[FeeRatePoint], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(_FIELDS)
        for p in points:
            writer.writerow([p.timestamp, p.avg_height, p.p10, p.p50, p.p90])


def load_feerates(path: Path = FEERATES_CSV) -> list[FeeRatePoint]:
    with path.open(newline="") as f:
        return [
            FeeRatePoint(
                timestamp=int(row["timestamp"]),
                avg_height=int(row["avg_height"]),
                p10=int(row["p10"]),
                p50=int(row["p50"]),
                p90=int(row["p90"]),
            )
            for row in csv.DictReader(f)
        ]


def fetch_mempool_fee_rates(url: str = MEMPOOL_FEE_RATES_URL) -> list[FeeRatePoint]:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        payload: list[dict[str, Any]] = json.load(response)
    return parse_mempool_fee_rates(payload)


def main() -> None:
    points = fetch_mempool_fee_rates()
    write_feerates(points, FEERATES_CSV)
    print(f"Wrote {len(points)} points to {FEERATES_CSV}")


if __name__ == "__main__":
    main()
