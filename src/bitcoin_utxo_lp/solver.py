from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Sequence

import pulp

from .model import BatchCoinSelectionModel, SimpleCoinSelectionModel
from .types import UTXO, SelectionResult, WasteEvaluation
from .waste_model import WasteCoinSelectionModel

_FOUND = (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible)

# CBC 2.10, warm-started, made Gomory cuts that cut off every selection
# better than the seed and then reported the seed as optimal. Without them it
# proves the same selections in about the same time; without TwoMir cuts as
# well it was four times slower.
_EXACT_CBC_OPTIONS = ("gomory off",)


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

        problem = model.build()
        if seed is not None:
            _warm_start(model, problem, seed)

        selected, is_optimal = _solve_exact(
            problem[0], model.utxos, problem[1], seed, deadline
        )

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

    It solves the problem without a change output and the one with it
    (build_changeless, build_with_change) and keeps the lesser waste, ties to
    the transaction without change. The result is optimal only when both are
    proven: each optimal, or without any selection.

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

        # Two problems, with and without the change output, rather than one
        # with a binary for it: the big-M bounds that binary needs grow with
        # the wallet's value, and on large wallets CBC's tolerances then let
        # it prove a worse selection optimal.
        changeless, changeless_x = model.build_changeless()
        with_change = model.build_with_change()
        if seed is not None:
            _warm_start(model.with_change_model(), with_change, seed)

        best: tuple[list[UTXO], WasteEvaluation] | None = None
        is_optimal = True
        # The changeless problem goes first, so a tie keeps the smaller
        # transaction.
        for prob, x_vars, problem_seed in (
            (changeless, changeless_x, None),
            (with_change[0], with_change[1], seed),
        ):
            selected, proven = _solve_optional(
                prob, model.utxos, x_vars, problem_seed, deadline
            )
            evaluation = None if selected is None else model.evaluate(selected)
            # A selection that cannot fund the payment once rounded is not a
            # proof, whatever CBC reports.
            is_optimal = (
                is_optimal and proven and (selected is None or evaluation is not None)
            )
            if selected is not None and evaluation is not None:
                if best is None or evaluation.waste_sats < best[1].waste_sats:
                    best = (selected, evaluation)

        if best is None:
            raise RuntimeError("No solution found that funds the payment.")
        selected, evaluation = best

        # The result comes from the selection alone, with the library's fee
        # rounding.
        return SelectionResult(
            selected=tuple(selected),
            change_sats=evaluation.change_sats,
            fee_sats=evaluation.fee_sats,
            tx_vbytes=evaluation.tx_vbytes,
            is_optimal=is_optimal,
        )


def _warm_start(
    model: SimpleCoinSelectionModel,
    problem: tuple[
        pulp.LpProblem,
        list[pulp.LpVariable],
        pulp.LpAffineExpression,
        pulp.LpVariable,
        pulp.LpVariable,
    ],
    seed: list[UTXO],
) -> None:
    """
    Sets the seed and its rounded figures as the initial values of build().
    CBC completes the balance's carry and change digits from them.
    """
    _, x_vars, _, fee_var, vbytes_var = problem
    fee_sats, tx_vbytes = model.evaluate_fee_and_vbytes(seed)
    seed_set = set(seed)
    for utxo, x in zip(model.utxos, x_vars, strict=True):
        x.setInitialValue(1 if utxo in seed_set else 0)
    fee_var.setInitialValue(fee_sats)
    vbytes_var.setInitialValue(tx_vbytes)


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
    selected, is_optimal = _solve_optional(prob, utxos, x_vars, seed, deadline)
    if selected is None:
        raise RuntimeError(
            f"No solution found. Status: {pulp.LpSolution[prob.sol_status]}"
        )
    return selected, is_optimal


def _solve_optional(
    prob: pulp.LpProblem,
    utxos: Sequence[UTXO],
    x_vars: Sequence[pulp.LpVariable],
    seed: list[UTXO] | None,
    deadline: float | None,
) -> tuple[list[UTXO] | None, bool]:
    """
    As _solve_exact, for a problem that may have no selection: returns
    (None, proven) when CBC finds none and there is no seed, with proven true
    only when CBC proved that no selection exists.
    """
    # Once the deadline has passed the exact pass is skipped: sol_status
    # then keeps its initial "no solution found" and the seed is returned.
    time_left = _remaining_seconds(deadline)
    if time_left is None or time_left > 0:
        prob.solve(
            pulp.PULP_CBC_CMD(
                msg=False,
                timeLimit=time_left,
                warmStart=seed is not None,
                options=list(_EXACT_CBC_OPTIONS),
            )
        )

    # LpStatus reports "Optimal" even when the time limit stopped the search
    # on a merely feasible solution; sol_status tells the two apart.
    if prob.sol_status in _FOUND:
        return _read_selection(utxos, x_vars), prob.sol_status == pulp.LpSolutionOptimal
    if seed is not None:
        return seed, False
    return None, prob.status == pulp.LpStatusInfeasible


def _remaining_seconds(deadline: float | None) -> float | None:
    if deadline is None:
        return None
    return deadline - time.monotonic()


def _read_selection(
    utxos: Sequence[UTXO], x_vars: Sequence[pulp.LpVariable]
) -> list[UTXO]:
    return [u for u, x in zip(utxos, x_vars, strict=True) if (x.value() or 0) > 0.5]
