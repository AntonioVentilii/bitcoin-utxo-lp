"""
The coin selection algorithms a simulation compares: the ported Core
algorithms and the library's two models, behind one Selector interface.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, Protocol, Sequence

from bitcoin_utxo_lp import (
    UTXO,
    SelectionParams,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
    WasteCoinSelectionModel,
    WasteMILPSolver,
)
from simulation.coinselection.approximate import (
    knapsack_solver,
    largest_first,
    select_coins_srd,
)
from simulation.coinselection.groups import CoreSelection, OutputGroup
from simulation.coinselection.search import coin_grinder
from simulation.coinselection.spend import (
    CoinSelectionParams,
    choose_selection_result,
    positive_groups,
)
from simulation.transactions import WITH_CHANGE


@dataclass(frozen=True, slots=True)
class Choice:
    """
    The inputs an algorithm picked; is_optimal when it can prove them best.
    has_change is the change output the algorithm decided on, or None when it
    leaves that to the simulator, as Core's algorithms leave it to GetChange.
    """

    inputs: tuple[UTXO, ...]
    is_optimal: bool | None = None
    has_change: bool | None = None


class Selector(Protocol):
    @property
    def name(self) -> str: ...

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None: ...


_CoreRun = Callable[
    [list[OutputGroup], int, CoinSelectionParams, random.Random],
    CoreSelection | None,
]


def _core_wallet(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    return choose_selection_result(groups, target, params, rng)


def _coin_grinder(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    return coin_grinder(
        positive_groups(groups),
        target,
        params.min_change_target,
        params.max_selection_weight,
    )


def _srd(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    return select_coins_srd(
        positive_groups(groups),
        target,
        params.change_fee,
        rng,
        params.max_selection_weight,
    )


def _knapsack(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    return knapsack_solver(
        groups, target, params.min_change_target, rng, params.max_selection_weight
    )


def _largest_first(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    # A naive wallet funds the change output and the smallest change it keeps.
    return largest_first(
        groups,
        target,
        params.change_fee + params.min_viable_change,
        params.max_selection_weight,
    )


@dataclass(frozen=True, slots=True)
class CoreSelector:
    """One of the ported algorithms, given Core's parameters for the payment."""

    name: str
    run: _CoreRun

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None:
        groups = [
            OutputGroup.from_utxo(u, params.effective_feerate, params.long_term_feerate)
            for u in utxos
        ]
        selection = self.run(groups, params.selection_target(payment_sats), params, rng)
        if selection is None:
            return None
        return Choice(inputs=tuple(g.utxo for g in selection.groups))


def _milp_params(payment_sats: int, params: CoinSelectionParams) -> SelectionParams:
    """The library's parameters for a payment, keeping Core's minimum viable change."""
    return SelectionParams(
        target_sats=payment_sats,
        fee_rate_sat_per_vb=params.effective_feerate / 1000,
        min_change_sats=params.min_viable_change,
        sizing=WITH_CHANGE,
    )


@dataclass(frozen=True, slots=True)
class MILPSelector:
    """The library's fee-minimising model, through its public API."""

    time_limit_seconds: int
    name: str = "MILP (bitcoin-utxo-lp)"

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None:
        model = SimpleCoinSelectionModel(
            utxos=list(utxos), params=_milp_params(payment_sats, params)
        )
        try:
            result = SimpleMILPSolver(self.time_limit_seconds).solve(model)
        except RuntimeError:
            return None
        return Choice(inputs=result.selected, is_optimal=result.is_optimal)


@dataclass(frozen=True, slots=True)
class WasteMILPSelector:
    """
    The library's waste-minimising model, through its public API, with Core's
    long-term and discard fee rates and change spend size for the payment.
    """

    time_limit_seconds: int
    name: str = "MILP, waste (bitcoin-utxo-lp)"

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None:
        model = WasteCoinSelectionModel(
            utxos=list(utxos),
            params=_milp_params(payment_sats, params),
            change_spend_vbytes=params.change_spend_size,
            long_term_fee_rate_sat_per_vb=params.long_term_feerate / 1000,
            discard_fee_rate_sat_per_vb=params.discard_feerate / 1000,
        )
        try:
            result = WasteMILPSolver(self.time_limit_seconds).solve(model)
        except RuntimeError:
            return None
        # The model decides on the change output with Core's per-input fees;
        # at fractional fee rates that can differ from what the simulator
        # would decide from the transaction's fee, so its choice is kept.
        return Choice(
            inputs=result.selected,
            is_optimal=result.is_optimal,
            has_change=result.change_sats > 0,
        )


def selectors(milp_time_limit_seconds: int) -> tuple[Selector, ...]:
    """Every algorithm the report compares."""
    return (
        CoreSelector("Core wallet (waste choice)", _core_wallet),
        CoreSelector("CoinGrinder", _coin_grinder),
        CoreSelector("Knapsack", _knapsack),
        CoreSelector("SRD", _srd),
        CoreSelector("Largest first", _largest_first),
        MILPSelector(milp_time_limit_seconds),
        WasteMILPSelector(milp_time_limit_seconds),
    )
