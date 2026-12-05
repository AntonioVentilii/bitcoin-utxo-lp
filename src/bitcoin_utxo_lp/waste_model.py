from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence

import pulp

from .model import SimpleCoinSelectionModel, round_fee_and_vbytes
from .types import UTXO, SelectionParams, WasteEvaluation

# Bitcoin Core's -consolidatefeerate: the fee rate a wallet expects to pay in
# the long run, below which spending more inputs now is cheaper than later.
DEFAULT_LONG_TERM_FEE_RATE_SAT_PER_VB = 10.0
# Bitcoin Core's floor for the discard fee rate (the dust relay fee): the rate
# at which spending the change later is costed.
DEFAULT_DISCARD_FEE_RATE_SAT_PER_VB = 3.0

# The integer vbytes and fee must sit exactly on their ceilings, not above:
# a fee pushed up would hide excess from the changeless limit. Each is held
# below its real value plus one, by this margin, kept above CBC's tolerances.
_CEIL_MARGIN = 1e-6


@dataclass(frozen=True, slots=True)
class WasteMILP:
    """The problem WasteCoinSelectionModel.build returns, with its variables."""

    problem: pulp.LpProblem
    x: list[pulp.LpVariable]
    has_change: pulp.LpVariable
    change: pulp.LpVariable
    excess: pulp.LpVariable
    fee: pulp.LpVariable
    vbytes: pulp.LpVariable


@dataclass(frozen=True, slots=True)
class WasteCoinSelectionModel:
    """
    Minimises Bitcoin Core's waste metric instead of today's fee:

      waste = sum over inputs of (fee now - fee at the long-term rate)
              + cost of change      with a change output
              + excess to miners    without one

    The cost of change is the change output's fee now plus spending it later
    at the discard rate. The transaction goes without change only when the
    excess stays within that cost, as Bitcoin Core's Branch and Bound does.
    Below the long-term rate an input costs less now than later, so the model
    consolidates; above it, it spends as few inputs as it can.

    params.sizing.change_output_vbytes is the change output this transaction
    may add, change_spend_vbytes the input that will spend it.
    """

    utxos: Sequence[UTXO]
    params: SelectionParams
    change_spend_vbytes: float
    long_term_fee_rate_sat_per_vb: float = DEFAULT_LONG_TERM_FEE_RATE_SAT_PER_VB
    discard_fee_rate_sat_per_vb: float = DEFAULT_DISCARD_FEE_RATE_SAT_PER_VB

    def _with_change(self) -> SimpleCoinSelectionModel:
        return SimpleCoinSelectionModel(utxos=self.utxos, params=self.params)

    def _without_change(self) -> SimpleCoinSelectionModel:
        sizing = replace(self.params.sizing, change_output_vbytes=0.0)
        return SimpleCoinSelectionModel(
            utxos=self.utxos, params=replace(self.params, sizing=sizing)
        )

    def _validate(self) -> None:
        self._with_change()._validate()
        if self.long_term_fee_rate_sat_per_vb < 0:
            raise ValueError("long_term_fee_rate_sat_per_vb must be >= 0")
        if self.discard_fee_rate_sat_per_vb < 0:
            raise ValueError("discard_fee_rate_sat_per_vb must be >= 0")
        if self.change_spend_vbytes < 0:
            raise ValueError("change_spend_vbytes must be >= 0")

    def _min_change(self) -> int:
        # A change output holds at least one sat, whatever the policy allows.
        return max(self.params.min_change_sats, 1)

    def _change_spend_fee(self) -> int:
        fee, _ = round_fee_and_vbytes(
            self.discard_fee_rate_sat_per_vb, self.change_spend_vbytes
        )
        return fee

    def cost_of_change(self) -> int:
        """The change output's fee now plus spending it at the discard rate."""
        change_fee, _ = round_fee_and_vbytes(
            self.params.fee_rate_sat_per_vb, self.params.sizing.change_output_vbytes
        )
        return change_fee + self._change_spend_fee()

    def _long_term_fee(self, utxo: UTXO) -> int:
        fee, _ = round_fee_and_vbytes(
            self.long_term_fee_rate_sat_per_vb, utxo.input_vbytes
        )
        return fee

    def _fixed_fee(self) -> int:
        # The overhead and the recipient cost the same whatever the inputs:
        # waste leaves them out, as Bitcoin Core's does.
        fee, _ = self._without_change().evaluate_fee_and_vbytes([])
        return fee

    def evaluate(self, selected: Sequence[UTXO]) -> WasteEvaluation | None:
        """
        The least-waste transaction `selected` can fund, with or without a
        change output, or None when it can fund neither. Ties go to the
        transaction without change, the smaller one.
        """
        total_in = sum(u.value_sats for u in selected)
        base = sum(self._long_term_fee(u) for u in selected) + self._fixed_fee()
        options: list[WasteEvaluation] = []

        fee, vbytes = self._without_change().evaluate_fee_and_vbytes(selected)
        excess = total_in - self.params.target_sats - fee
        if 0 <= excess <= self.cost_of_change():
            options.append(
                WasteEvaluation(
                    change_sats=0,
                    excess_sats=excess,
                    fee_sats=fee + excess,
                    tx_vbytes=vbytes,
                    waste_sats=fee + excess - base,
                )
            )

        fee, vbytes = self._with_change().evaluate_fee_and_vbytes(selected)
        change = total_in - self.params.target_sats - fee
        if change >= self._min_change():
            options.append(
                WasteEvaluation(
                    change_sats=change,
                    excess_sats=0,
                    fee_sats=fee,
                    tx_vbytes=vbytes,
                    waste_sats=fee + self._change_spend_fee() - base,
                )
            )

        return min(options, key=lambda o: o.waste_sats, default=None)

    def build(self) -> WasteMILP:
        """
        The exact problem. As in SimpleCoinSelectionModel.build, vbytes and
        fee are integers, so it optimises the rounded figures evaluate()
        reports; a binary decides whether the change output exists. Its
        objective value is the waste.
        """
        self._validate()
        with_change = self._with_change()
        p = self.params
        x, input_vb_expr, total_in_expr = with_change._selection_vars()

        prob = pulp.LpProblem("coin_selection_waste", pulp.LpMinimize)
        has_change = pulp.LpVariable("has_change", cat=pulp.LpBinary)
        change = pulp.LpVariable("change_sats", lowBound=0, cat=pulp.LpInteger)
        excess = pulp.LpVariable("excess_sats", lowBound=0, cat=pulp.LpInteger)
        vbytes = pulp.LpVariable("tx_vbytes", lowBound=0, cat=pulp.LpInteger)
        fee = pulp.LpVariable("fee_sats", lowBound=0, cat=pulp.LpInteger)

        real_vbytes = (
            self._without_change().fixed_vbytes()
            + input_vb_expr
            + p.sizing.change_output_vbytes * has_change
        )
        prob += (vbytes >= real_vbytes), "vbytes_ceil"
        prob += (vbytes <= real_vbytes + 1 - _CEIL_MARGIN), "vbytes_ceil_tight"
        prob += (fee >= p.fee_rate_sat_per_vb * vbytes), "fee_ceil"
        prob += (
            (fee <= p.fee_rate_sat_per_vb * vbytes + 1 - _CEIL_MARGIN),
            "fee_ceil_tight",
        )

        prob += (total_in_expr == p.target_sats + fee + change + excess), "balance"

        # With a change output: change at least the minimum, no excess.
        # Without: no change, and the excess within the cost of change.
        max_change = max(sum(u.value_sats for u in self.utxos) - p.target_sats, 0)
        prob += (change >= self._min_change() * has_change), "min_change"
        prob += (change <= max_change * has_change), "change_needs_output"
        prob += (excess <= self.cost_of_change() * (1 - has_change)), "max_excess"

        long_term_fees = pulp.lpSum(
            [self._long_term_fee(u) * x_i for u, x_i in zip(self.utxos, x)]
        )
        waste = (
            fee
            + excess
            + self._change_spend_fee() * has_change
            - long_term_fees
            - self._fixed_fee()
        )
        prob += waste, "minimise_waste"

        return WasteMILP(prob, x, has_change, change, excess, fee, vbytes)

    def build_seed(self) -> tuple[pulp.LpProblem, list[pulp.LpVariable]]:
        """
        A quick first pass, as (problem, x_vars): the seed of
        SimpleCoinSelectionModel. Its selections fund a change output of at
        least min_change_sats, so they are valid here too.
        """
        self._validate()
        return self._with_change().build_seed()
