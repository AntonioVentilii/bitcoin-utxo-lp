from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Sequence

import pulp

from .model import BatchCoinSelectionModel, SimpleCoinSelectionModel
from .types import UTXO, SelectionResult
from .waste_model import WasteCoinSelectionModel

_FOUND = (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible)


@dataclass(frozen=True, slots=True)
class SimpleMILPSolver:
    """
    MILP solver for the SimpleCoinSelectionModel and the
    BatchCoinSelectionModel using PuLP.

    Notes:
      - This model ALWAYS creates change and requires change >= min_change_sats.
      - If no feasible solution exists under that policy, it will fail (by design).
      - With a time limit, the best solution found so far is returned with
        is_optimal=False when the solver could not prove it optimal in time.
        The limit is shared by the seed pass and the exact model; building
        the models for very large UTXO sets takes extra time on top. When
        CBC finds nothing in time, the model's greedy seed stands in, so a
        set that can fund the payment with the seed's margin always gets a
        selection.
    """

    time_limit_seconds: int | None = None

    def solve(
        self, model: SimpleCoinSelectionModel | BatchCoinSelectionModel
    ) -> SelectionResult:
        if isinstance(model, BatchCoinSelectionModel):
            model = model.as_single_payment()

        deadline = _deadline(self.time_limit_seconds)
        seed = _seed_selection(
            model.utxos, model.build_seed(), model.greedy_seed, deadline
        )

        prob, x_vars, change_var, fee_var, vbytes_var = model.build()
        if seed is not None:
            fee_sats, tx_vbytes = model.evaluate_fee_and_vbytes(seed)
            seed_set = set(seed)
            for utxo, x in zip(model.utxos, x_vars):
                x.setInitialValue(1 if utxo in seed_set else 0)
            fee_var.setInitialValue(fee_sats)
            vbytes_var.setInitialValue(tx_vbytes)
            change_var.setInitialValue(
                sum(u.value_sats for u in seed) - model.params.target_sats - fee_sats
            )

        selected, is_optimal = _solve_exact(prob, model.utxos, x_vars, seed, deadline)

        # Recompute fee/vbytes in a deterministic integer way
        fee_sats, tx_vbytes = model.evaluate_fee_and_vbytes(selected)

        # Sanity: compute change from balance with integer fee/vbytes
        total_in = sum(u.value_sats for u in selected)
        change_sats = total_in - model.params.target_sats - fee_sats

        # The model already works in rounded integers; this only guards against
        # the solver's floating-point tolerances drifting by a sat.
        if change_sats < model.params.min_change_sats:
            raise RuntimeError(
                "Solution violates min_change after integer fee rounding."
            )

        return SelectionResult(
            selected=tuple(selected),
            change_sats=int(change_sats),
            fee_sats=int(fee_sats),
            tx_vbytes=int(tx_vbytes),
            is_optimal=is_optimal,
        )


@dataclass(frozen=True, slots=True)
class WasteMILPSolver:
    """
    MILP solver for the WasteCoinSelectionModel using PuLP, with the same
    time limit, seed pass and is_optimal contract as SimpleMILPSolver.

    The result is the least-waste transaction the selection funds
    (WasteCoinSelectionModel.evaluate): change_sats is 0 when it has no change
    output, and fee_sats then includes the excess given to the miners.
    """

    time_limit_seconds: int | None = None

    def solve(self, model: WasteCoinSelectionModel) -> SelectionResult:
        deadline = _deadline(self.time_limit_seconds)
        seed = _seed_selection(
            model.utxos, model.build_seed(), model.greedy_seed, deadline
        )
        seed_evaluation = None if seed is None else model.evaluate(seed)

        milp = model.build()
        if seed is not None and seed_evaluation is not None:
            seed_set = set(seed)
            for utxo, x in zip(model.utxos, milp.x):
                x.setInitialValue(1 if utxo in seed_set else 0)
            # fee and vbytes are those of the transaction with change, which
            # the MILP keeps whether or not the change output is chosen.
            with_change = SimpleCoinSelectionModel(model.utxos, model.params)
            fee_with_change, vbytes_with_change = with_change.evaluate_fee_and_vbytes(
                seed
            )
            milp.has_change.setInitialValue(1 if seed_evaluation.has_change else 0)
            milp.excess.setInitialValue(seed_evaluation.excess_sats)
            milp.fee.setInitialValue(fee_with_change)
            milp.vbytes.setInitialValue(vbytes_with_change)
        else:
            seed = None

        selected, is_optimal = _solve_exact(
            milp.problem, model.utxos, milp.x, seed, deadline
        )

        # The result comes from the selection alone, with the library's fee
        # rounding; the binary only guided the search.
        evaluation = model.evaluate(selected)
        if evaluation is None:
            raise RuntimeError("Solution cannot fund the payment after fee rounding.")

        return SelectionResult(
            selected=tuple(selected),
            change_sats=evaluation.change_sats,
            fee_sats=evaluation.fee_sats,
            tx_vbytes=evaluation.tx_vbytes,
            is_optimal=is_optimal,
        )


def _deadline(time_limit_seconds: int | None) -> float | None:
    if time_limit_seconds is None:
        return None
    return time.monotonic() + time_limit_seconds


def _seed_selection(
    utxos: Sequence[UTXO],
    seed_problem: tuple[pulp.LpProblem, list[pulp.LpVariable]],
    greedy_seed: Callable[[], list[UTXO] | None],
    deadline: float | None,
) -> list[UTXO] | None:
    """
    The seed problem's selection, or the greedy one when CBC finds none in
    the time left: on a very large set the time limit can run out during
    CBC's presolve, and without a seed the exact pass then has no time
    either, so the solve would end with no selection at all.
    """
    prob, x_vars = seed_problem
    time_left = _remaining_seconds(deadline)
    if time_left is not None and time_left <= 0:
        return greedy_seed()
    prob.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=time_left))
    if prob.sol_status not in _FOUND:
        return greedy_seed()
    return _read_selection(utxos, x_vars)


def _solve_exact(
    prob: pulp.LpProblem,
    utxos: Sequence[UTXO],
    x_vars: Sequence[pulp.LpVariable],
    seed: list[UTXO] | None,
    deadline: float | None,
) -> tuple[list[UTXO], bool]:
    """
    Runs the exact problem, warm-started from the seed when there is one, and
    returns (selection, is_optimal). Falls back to the seed when CBC finds
    nothing in time; raises RuntimeError when there is no seed either.
    """
    # Once the deadline has passed the exact pass is skipped: sol_status
    # then keeps its initial "no solution found" and the seed is returned.
    time_left = _remaining_seconds(deadline)
    if time_left is None or time_left > 0:
        prob.solve(
            pulp.PULP_CBC_CMD(
                msg=False, timeLimit=time_left, warmStart=seed is not None
            )
        )

    # LpStatus reports "Optimal" even when the time limit stopped the search
    # on a merely feasible solution; sol_status tells the two apart.
    if prob.sol_status in _FOUND:
        return _read_selection(utxos, x_vars), prob.sol_status == pulp.LpSolutionOptimal
    if seed is not None:
        return seed, False
    raise RuntimeError(f"No solution found. Status: {pulp.LpSolution[prob.sol_status]}")


def _remaining_seconds(deadline: float | None) -> float | None:
    if deadline is None:
        return None
    return deadline - time.monotonic()


def _read_selection(
    utxos: Sequence[UTXO], x_vars: Sequence[pulp.LpVariable]
) -> list[UTXO]:
    return [u for u, x in zip(utxos, x_vars) if (x.value() or 0) > 0.5]
