from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Sequence

import pulp

from .model import BatchCoinSelectionModel, SimpleCoinSelectionModel
from .types import UTXO, SelectionResult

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
        the models for very large UTXO sets takes extra time on top.
    """

    time_limit_seconds: int | None = None

    def solve(
        self, model: SimpleCoinSelectionModel | BatchCoinSelectionModel
    ) -> SelectionResult:
        if isinstance(model, BatchCoinSelectionModel):
            model = model.as_single_payment()

        deadline = (
            None
            if self.time_limit_seconds is None
            else time.monotonic() + self.time_limit_seconds
        )

        seed = self._seed_selection(model, deadline)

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
            selected = _read_selection(model.utxos, x_vars)
            is_optimal = prob.sol_status == pulp.LpSolutionOptimal
        elif seed is not None:
            selected = seed
            is_optimal = False
        else:
            raise RuntimeError(
                f"No solution found. Status: {pulp.LpSolution[prob.sol_status]}"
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

    def _seed_selection(
        self, model: SimpleCoinSelectionModel, deadline: float | None
    ) -> list[UTXO] | None:
        prob, x_vars = model.build_seed()
        time_left = _remaining_seconds(deadline)
        if time_left is not None and time_left <= 0:
            return None
        prob.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=time_left))
        if prob.sol_status not in _FOUND:
            return None
        return _read_selection(model.utxos, x_vars)


def _remaining_seconds(deadline: float | None) -> float | None:
    if deadline is None:
        return None
    return deadline - time.monotonic()


def _read_selection(
    utxos: Sequence[UTXO], x_vars: Sequence[pulp.LpVariable]
) -> list[UTXO]:
    return [u for u, x in zip(utxos, x_vars) if (x.value() or 0) > 0.5]
