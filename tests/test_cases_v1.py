from __future__ import annotations

import json
from pathlib import Path

import pytest

from bitcoin_utxo_lp import (
    CASES_FORMAT_VERSION,
    UTXO,
    SavedCase,
    SelectionParams,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
    TxSizing,
    load_cases,
)

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "cases_v1.json"

ONE_CASE = {
    "base_overhead_vbytes": "10.0",
    "recipient_output_vbytes": "31.0",
    "change_output_vbytes": "31.0",
    "target_sats": 20_000,
    "fee_rate_sat_per_vb": "2.0",
    "min_change_sats": 546,
    "utxos": [
        {"value_sats": 15_000, "input_vbytes": "68"},
        {"value_sats": 9_000, "input_vbytes": "148"},
    ],
}


def _saved_fixture_cases() -> list[SavedCase]:
    if not FIXTURE_PATH.exists():
        pytest.skip(
            f"Missing fixture {FIXTURE_PATH}. Generate it with: "
            "poetry run python tests/utils/gen_cases.py"
        )
    return load_cases(FIXTURE_PATH)


def _write_cases(tmp_path: Path, version: int, *cases: dict[str, object]) -> Path:
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({"version": version, "cases": list(cases)}))
    return path


def test_load_cases_reads_the_numbers_saved_as_strings(tmp_path: Path) -> None:
    path = _write_cases(
        tmp_path, CASES_FORMAT_VERSION, {**ONE_CASE, "expect": "feasible"}
    )

    assert load_cases(path) == [
        SavedCase(
            utxos=(
                UTXO(f"{0:064x}", 0, 15_000, 68.0),
                UTXO(f"{1:064x}", 1, 9_000, 148.0),
            ),
            params=SelectionParams(
                target_sats=20_000,
                fee_rate_sat_per_vb=2.0,
                min_change_sats=546,
                sizing=TxSizing(10.0, 31.0, 31.0),
            ),
            expect="feasible",
        )
    ]


def test_load_cases_without_an_expected_outcome(tmp_path: Path) -> None:
    (case,) = load_cases(_write_cases(tmp_path, CASES_FORMAT_VERSION, ONE_CASE))

    assert case.expect is None


def test_load_cases_refuses_another_format_version(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="version"):
        load_cases(_write_cases(tmp_path, CASES_FORMAT_VERSION + 1, ONE_CASE))


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"expect": "feasable"}, "expect"),
        ({"target_sats": None}, "target_sats"),
        ({"fee_rate_sat_per_vb": True}, "fee_rate_sat_per_vb"),
        ({"utxos": {}}, "utxos"),
        ({"utxos": [{"value_sats": 1_000}]}, "input_vbytes"),
    ],
)
def test_load_cases_refuses_a_case_off_the_format(
    tmp_path: Path, change: dict[str, object], error: str
) -> None:
    path = _write_cases(tmp_path, CASES_FORMAT_VERSION, {**ONE_CASE, **change})

    with pytest.raises(ValueError, match=error):
        load_cases(path)


@pytest.mark.parametrize("case", _saved_fixture_cases())
def test_saved_cases_v1_invariants(case: SavedCase) -> None:
    utxos, params = case.utxos, case.params
    model = SimpleCoinSelectionModel(utxos=utxos, params=params)
    solver = SimpleMILPSolver(time_limit_seconds=5)

    if case.expect == "infeasible":
        with pytest.raises(RuntimeError):
            solver.solve(model)
        return

    res = solver.solve(model)

    # Core invariants
    total_in = sum(u.value_sats for u in res.selected)
    assert total_in == params.target_sats + res.fee_sats + res.change_sats
    assert res.change_sats >= params.min_change_sats
    assert res.tx_vbytes > 0
    assert res.fee_sats > 0

    # Selected UTXOs must be subset of candidates
    candidate_keys = {(u.txid, u.vout) for u in utxos}
    selected_keys = {(u.txid, u.vout) for u in res.selected}
    assert selected_keys.issubset(candidate_keys)
