"""
What src/wallet/spend.cpp adds around the algorithms: the parameters
CreateTransactionInternal sets, the positive groups and ChooseSelectionResult.
Part of the MIT port (see __init__.py).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Sequence

from simulation.coinselection.approximate import knapsack_solver, select_coins_srd
from simulation.coinselection.groups import (
    DEFAULT_CONSOLIDATE_FEERATE,
    DUST_RELAY_TX_FEE,
    MAX_STANDARD_TX_WEIGHT,
    P2WPKH_DUST_VBYTES,
    P2WPKH_INPUT_VBYTES,
    P2WPKH_OUTPUT_VBYTES,
    TX_HEADER_VBYTES,
    WITNESS_SCALE_FACTOR,
    CoreSelection,
    OutputGroup,
    fee_for,
    waste,
)
from simulation.coinselection.search import coin_grinder, select_coins_bnb


@dataclass(frozen=True, slots=True)
class CoinSelectionParams:
    """
    CoinSelectionParams as CreateTransactionInternal fills it for a P2WPKH
    wallet paying one recipient. Fee rates are in sat/kvB.
    """

    effective_feerate: int
    min_change_target: int
    long_term_feerate: int = DEFAULT_CONSOLIDATE_FEERATE
    # GetDiscardRate: the 1008-block estimate capped at 10 sat/vB, floored at
    # the dust relay fee. The simulator has no estimator and takes the floor.
    discard_feerate: int = DUST_RELAY_TX_FEE
    change_output_size: int = P2WPKH_OUTPUT_VBYTES
    change_spend_size: int = P2WPKH_INPUT_VBYTES
    tx_noinputs_size: int = TX_HEADER_VBYTES + P2WPKH_OUTPUT_VBYTES
    max_tx_weight: int = MAX_STANDARD_TX_WEIGHT

    @property
    def change_fee(self) -> int:
        return fee_for(self.effective_feerate, self.change_output_size)

    @property
    def cost_of_change(self) -> int:
        return fee_for(self.discard_feerate, self.change_spend_size) + self.change_fee

    @property
    def min_viable_change(self) -> int:
        change_spend_fee = fee_for(self.discard_feerate, self.change_spend_size)
        dust = fee_for(self.discard_feerate, P2WPKH_DUST_VBYTES)
        return max(change_spend_fee + 1, dust)

    @property
    def max_changeless_selection_weight(self) -> int:
        """The weight left for inputs in a transaction without change."""
        return self.max_tx_weight - self.tx_noinputs_size * WITNESS_SCALE_FACTOR

    @property
    def max_selection_weight(self) -> int:
        """The weight left for inputs once a change output is added."""
        return (
            self.max_changeless_selection_weight
            - self.change_output_size * WITNESS_SCALE_FACTOR
        )

    def selection_target(self, recipients_sum: int) -> int:
        """The payment plus the fee for everything but the inputs and change."""
        return recipients_sum + fee_for(self.effective_feerate, self.tx_noinputs_size)


def positive_groups(groups: Sequence[OutputGroup]) -> list[OutputGroup]:
    """The positive_group of GroupOutputs: coins worth more than their fee."""
    return [g for g in groups if g.effective_value > 0]


def _less_waste(
    a: CoreSelection, b: CoreSelection, params: CoinSelectionParams
) -> bool:
    """SelectionResult::operator<: less waste, then more inputs."""
    waste_a = waste(
        a, params.min_viable_change, params.cost_of_change, params.change_fee
    )
    waste_b = waste(
        b, params.min_viable_change, params.cost_of_change, params.change_fee
    )
    return waste_a < waste_b or (waste_a == waste_b and len(a.groups) > len(b.groups))


def choose_selection_result(
    groups: Sequence[OutputGroup],
    selection_target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    """
    ChooseSelectionResult: run BnB, Knapsack, CoinGrinder (from three times
    the long-term fee rate) and SRD, and keep the result with the least waste.
    """
    positive_group = positive_groups(groups)
    results: list[CoreSelection] = []

    bnb = select_coins_bnb(
        positive_group,
        selection_target,
        params.cost_of_change,
        params.max_changeless_selection_weight,
    )
    if bnb is not None:
        results.append(bnb)

    knapsack = knapsack_solver(
        groups,
        selection_target,
        params.min_change_target,
        rng,
        params.max_selection_weight,
    )
    if knapsack is not None:
        results.append(knapsack)

    if params.effective_feerate > 3 * params.long_term_feerate:
        cg = coin_grinder(
            positive_group,
            selection_target,
            params.min_change_target,
            params.max_selection_weight,
        )
        if cg is not None:
            results.append(cg)

    srd = select_coins_srd(
        positive_group,
        selection_target,
        params.change_fee,
        rng,
        params.max_selection_weight,
    )
    if srd is not None:
        results.append(srd)

    best: CoreSelection | None = None
    for candidate in results:
        if best is None or _less_waste(candidate, best, params):
            best = candidate
    return best
