from __future__ import annotations

import math
import time
from typing import Any

import pulp
import pytest

import bitcoin_utxo_lp.solver as solver_module
from bitcoin_utxo_lp import (
    UTXO,
    SelectionParams,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
    TxSizing,
)


def _default_sizing() -> TxSizing:
    return TxSizing(
        base_overhead_vbytes=10.0,
        recipient_output_vbytes=31.0,
        change_output_vbytes=31.0,
    )


def test_evaluate_fee_and_vbytes_known_case() -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=1000, input_vbytes=68.0)
    params = SelectionParams(
        target_sats=300,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )

    model = SimpleCoinSelectionModel(utxos=[utxo], params=params)
    fee_sats, tx_vbytes = model.evaluate_fee_and_vbytes([utxo])

    assert tx_vbytes == 140  # 10 + 31 + 31 + 68
    assert fee_sats == 140  # 1 sat/vB


def test_solver_single_utxo_happy_path() -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=1000, input_vbytes=68.0)
    params = SelectionParams(
        target_sats=300,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )

    res = SimpleMILPSolver().solve(SimpleCoinSelectionModel([utxo], params))

    assert len(res.selected) == 1
    assert res.fee_sats == 140
    assert res.change_sats == 560
    assert res.tx_vbytes == 140
    assert res.is_optimal

    # invariants
    assert res.total_input_sats == params.target_sats + res.fee_sats + res.change_sats
    assert res.change_sats >= params.min_change_sats


def test_infeasible_target_too_large_raises() -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=1000, input_vbytes=68.0)
    params = SelectionParams(
        target_sats=2000,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )

    with pytest.raises(RuntimeError):
        SimpleMILPSolver().solve(SimpleCoinSelectionModel([utxo], params))


def test_infeasible_due_to_min_change_raises() -> None:
    # With one 1000 sat input and fee 140,
    # if target=860 => change=0 which violates min_change=1
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=1000, input_vbytes=68.0)
    params = SelectionParams(
        target_sats=860,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )

    with pytest.raises(RuntimeError):
        SimpleMILPSolver().solve(SimpleCoinSelectionModel([utxo], params))


@pytest.mark.parametrize("fee_rate", [3.7, 12.3])
def test_fractional_fee_rate_is_feasible(fee_rate: float) -> None:
    # An obviously fundable payment: the fee is not a whole number of sats
    # before rounding. Two inputs are needed and enough; {50k, 30k} and
    # {50k, 20k} cost the same, so only the count is asserted.
    utxos = [
        UTXO(txid=f"{i:064x}", vout=0, value_sats=v, input_vbytes=67.75)
        for i, v in enumerate([50_000, 30_000, 20_000, 8_000])
    ]
    params = SelectionParams(
        target_sats=60_000,
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=546,
        sizing=_default_sizing(),
    )

    res = SimpleMILPSolver().solve(SimpleCoinSelectionModel(utxos, params))

    assert len(res.selected) == 2
    assert res.tx_vbytes == math.ceil(72 + 2 * 67.75)
    assert res.fee_sats == math.ceil(fee_rate * res.tx_vbytes)
    assert res.total_input_sats == params.target_sats + res.fee_sats + res.change_sats
    assert res.change_sats >= params.min_change_sats


@pytest.mark.parametrize("fee_rate", [1.0, 3.7, 12.3])
def test_seed_selection_is_valid_after_rounding(fee_rate: float) -> None:
    # The seed pass keeps a margin for rounding, so whatever it selects must
    # still leave at least min_change once the fee is rounded up.
    utxos = [
        UTXO(txid=f"{i:064x}", vout=0, value_sats=v, input_vbytes=s)
        for i, (v, s) in enumerate(
            [(50_000, 67.75), (30_000, 57.5), (20_000, 91.0), (8_000, 148.0)]
        )
    ]
    params = SelectionParams(
        target_sats=60_000,
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=546,
        sizing=_default_sizing(),
    )
    model = SimpleCoinSelectionModel(utxos, params)

    prob, x_vars = model.build_seed()
    prob.solve(pulp.PULP_CBC_CMD(msg=False))
    selected = [u for u, x in zip(utxos, x_vars, strict=True) if (x.value() or 0) > 0.5]
    fee_sats, _ = model.evaluate_fee_and_vbytes(selected)

    assert selected
    total_in = sum(u.value_sats for u in selected)
    assert total_in - params.target_sats - fee_sats >= params.min_change_sats


def _stop_cbc_with(monkeypatch: pytest.MonkeyPatch, sol_status: int) -> None:
    # A real time limit is not reproducible, so replay what PuLP reports when
    # CBC stops early: LpStatus still says "Optimal" (or "Not Solved"), and
    # only sol_status tells whether the selection was proven optimal.
    def fake_solve(self: pulp.LpProblem, *_args: Any, **_kwargs: Any) -> int:
        found = sol_status in (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible)
        # Every UTXO selected; the solver recomputes fee and change itself.
        for var in self.variables():
            var.varValue = (1 if var.name.startswith("x_") else 0) if found else None
        self.sol_status = sol_status
        self.status = pulp.LpStatusOptimal if found else pulp.LpStatusNotSolved
        return int(self.status)

    monkeypatch.setattr(pulp.LpProblem, "solve", fake_solve)


def test_time_limited_feasible_selection_is_returned_not_optimal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=1000, input_vbytes=68.0)
    params = SelectionParams(
        target_sats=300,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )
    _stop_cbc_with(monkeypatch, pulp.LpSolutionIntegerFeasible)

    res = SimpleMILPSolver(time_limit_seconds=1).solve(
        SimpleCoinSelectionModel([utxo], params)
    )

    assert not res.is_optimal
    assert res.selected == (utxo,)
    assert res.fee_sats == 140
    assert res.change_sats == 560


@pytest.mark.parametrize("fee_rate", [1.0, 3.7, 12.3])
def test_greedy_seed_is_valid_after_rounding(fee_rate: float) -> None:
    utxos = [
        UTXO(txid=f"{i:064x}", vout=0, value_sats=v, input_vbytes=s)
        for i, (v, s) in enumerate(
            [(50_000, 67.75), (30_000, 57.5), (20_000, 91.0), (8_000, 148.0)]
        )
    ]
    params = SelectionParams(
        target_sats=60_000,
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=546,
        sizing=_default_sizing(),
    )
    model = SimpleCoinSelectionModel(utxos, params)

    selected = model.greedy_seed()

    assert selected
    fee_sats, _ = model.evaluate_fee_and_vbytes(selected)
    total_in = sum(u.value_sats for u in selected)
    assert total_in - params.target_sats - fee_sats >= params.min_change_sats


def test_greedy_seed_is_none_when_the_set_cannot_fund() -> None:
    utxos = [UTXO(txid="a" * 64, vout=0, value_sats=1000, input_vbytes=68.0)]
    params = SelectionParams(
        target_sats=5_000,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )

    assert SimpleCoinSelectionModel(utxos, params).greedy_seed() is None


def test_time_limit_before_cbc_finds_any_selection_returns_the_greedy_seed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # What examples/large_number_of_utxos.py hit: on 100,000 UTXOs CBC spends
    # the shared limit presolving the seed problem and finds nothing, and the
    # exact pass then has no time left.
    utxos = [
        UTXO(txid=f"{i:064x}", vout=0, value_sats=10_000, input_vbytes=68.0)
        for i in range(3)
    ]
    params = SelectionParams(
        target_sats=15_000,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=546,
        sizing=_default_sizing(),
    )
    _stop_cbc_with(monkeypatch, pulp.LpSolutionNoSolutionFound)

    res = SimpleMILPSolver(time_limit_seconds=1).solve(
        SimpleCoinSelectionModel(utxos, params)
    )

    assert not res.is_optimal
    assert len(res.selected) == 2
    assert res.fee_sats == 72 + 2 * 68
    assert res.change_sats == 20_000 - 15_000 - res.fee_sats


def test_time_spent_before_the_seed_pass_returns_the_greedy_seed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Building the models of a very large set can use up the whole limit
    # before CBC starts; a clock that jumps past the deadline after it is set
    # replays that without a real wait.
    class _ExpiredAfterFirstRead:
        def __init__(self) -> None:
            self.reads = 0

        def monotonic(self) -> float:
            self.reads += 1
            return 0.0 if self.reads == 1 else 2.0

    utxos = [
        UTXO(txid=f"{i:064x}", vout=0, value_sats=10_000, input_vbytes=68.0)
        for i in range(3)
    ]
    params = SelectionParams(
        target_sats=15_000,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=546,
        sizing=_default_sizing(),
    )
    cbc_runs: list[str] = []

    def record_solve(self: pulp.LpProblem, *_args: Any, **_kwargs: Any) -> int:
        cbc_runs.append(self.name)
        return int(pulp.LpStatusNotSolved)

    monkeypatch.setattr(solver_module, "time", _ExpiredAfterFirstRead())
    monkeypatch.setattr(pulp.LpProblem, "solve", record_solve)

    res = SimpleMILPSolver(time_limit_seconds=1).solve(
        SimpleCoinSelectionModel(utxos, params)
    )

    assert cbc_runs == []
    assert not res.is_optimal
    assert len(res.selected) == 2
    assert res.fee_sats == 72 + 2 * 68
    assert res.change_sats == 20_000 - 15_000 - res.fee_sats


def test_time_limit_without_any_selection_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 442 sats fund the exact model (fee 140, change 2) but not the seed's
    # rounding margin, so the greedy seed has nothing to stand in with either.
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=442, input_vbytes=68.0)
    params = SelectionParams(
        target_sats=300,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )
    _stop_cbc_with(monkeypatch, pulp.LpSolutionNoSolutionFound)

    with pytest.raises(RuntimeError, match="No solution found"):
        SimpleMILPSolver(time_limit_seconds=1).solve(
            SimpleCoinSelectionModel([utxo], params)
        )


def test_exact_pass_is_skipped_once_the_time_limit_is_spent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=1000, input_vbytes=68.0)
    params = SelectionParams(
        target_sats=300,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )
    calls: list[str] = []

    # The seed pass finds a selection but uses up the whole limit.
    def slow_seed_solve(self: pulp.LpProblem, *_args: Any, **_kwargs: Any) -> int:
        calls.append(self.name)
        time.sleep(1.1)
        for var in self.variables():
            var.varValue = 1
        self.sol_status = pulp.LpSolutionIntegerFeasible
        self.status = pulp.LpStatusOptimal
        return int(self.status)

    monkeypatch.setattr(pulp.LpProblem, "solve", slow_seed_solve)

    res = SimpleMILPSolver(time_limit_seconds=1).solve(
        SimpleCoinSelectionModel([utxo], params)
    )

    assert calls == ["coin_selection_seed"]
    assert not res.is_optimal
    assert res.selected == (utxo,)
