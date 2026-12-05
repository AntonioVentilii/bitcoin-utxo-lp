from __future__ import annotations

import math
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


@dataclass(frozen=True, slots=True)
class WasteMILP:
    """The problem WasteCoinSelectionModel.build returns, with its variables."""

    problem: pulp.LpProblem
    x: list[pulp.LpVariable]
    has_change: pulp.LpVariable
    excess: pulp.LpVariable
    fee: pulp.LpVariable
    vbytes: pulp.LpVariable


@dataclass(frozen=True, slots=True)
class WasteCoinSelectionModel:
    """
    Minimises Bitcoin Core's waste metric instead of today's fee:

      waste = sum over inputs of (fee now - fee at the long-term rate)
              + cost of change      with a change output
              + excess              without one

    As in Core, each input's fees are rounded up on their own. The cost of
    change is the change output's fee now plus spending it later at the
    discard rate. The excess is what the inputs' effective value (value less
    their fee now) leaves above the payment and the fee of the overhead and
    recipient outputs; it goes to the miners. A transaction goes without
    change only when the excess is between 0 and the cost of change, Bitcoin
    Core's Branch and Bound window. With change, the change left after the
    transaction's own rounded fee is at least min_change_sats.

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

    def _input_fee(self, utxo: UTXO) -> int:
        fee, _ = round_fee_and_vbytes(
            self.params.fee_rate_sat_per_vb, utxo.input_vbytes
        )
        return fee

    def _long_term_fee(self, utxo: UTXO) -> int:
        fee, _ = round_fee_and_vbytes(
            self.long_term_fee_rate_sat_per_vb, utxo.input_vbytes
        )
        return fee

    def _fixed_fee(self) -> int:
        # The overhead and the recipient: the fee a transaction pays before
        # any input or change output.
        fee, _ = self._without_change().evaluate_fee_and_vbytes([])
        return fee

    def cost_of_change(self) -> int:
        """The change output's fee now plus spending it at the discard rate."""
        change_fee, _ = round_fee_and_vbytes(
            self.params.fee_rate_sat_per_vb, self.params.sizing.change_output_vbytes
        )
        spend_fee, _ = round_fee_and_vbytes(
            self.discard_fee_rate_sat_per_vb, self.change_spend_vbytes
        )
        return change_fee + spend_fee

    def evaluate(self, selected: Sequence[UTXO]) -> WasteEvaluation | None:
        """
        The least-waste transaction `selected` can fund, with or without a
        change output, or None when it can fund neither. Ties go to the
        transaction without change, the smaller one.
        """
        total_in = sum(u.value_sats for u in selected)
        input_waste = sum(self._input_fee(u) - self._long_term_fee(u) for u in selected)
        excess = (
            total_in
            - sum(self._input_fee(u) for u in selected)
            - self.params.target_sats
            - self._fixed_fee()
        )
        options: list[WasteEvaluation] = []

        if 0 <= excess <= self.cost_of_change():
            _, vbytes = self._without_change().evaluate_fee_and_vbytes(selected)
            options.append(
                WasteEvaluation(
                    change_sats=0,
                    excess_sats=excess,
                    fee_sats=total_in - self.params.target_sats,
                    tx_vbytes=vbytes,
                    waste_sats=input_waste + excess,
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
                    waste_sats=input_waste + self.cost_of_change(),
                )
            )

        return min(options, key=lambda o: o.waste_sats, default=None)

    def build(self) -> WasteMILP:
        """
        The exact problem. The waste and the changeless window are linear in
        the selection with whole-sat coefficients, as evaluate() computes them,
        and a binary decides whether the change output exists. With it, vbytes
        and fee are integers bounded below by their real values, as in
        SimpleCoinSelectionModel.build, so the change is checked against the
        same rounded fee evaluate() reports. The objective value is the waste.
        """
        self._validate()
        with_change = self._with_change()
        p = self.params
        x, input_vb_expr, total_in_expr = with_change._selection_vars()

        prob = pulp.LpProblem("coin_selection_waste", pulp.LpMinimize)
        has_change = pulp.LpVariable("has_change", cat=pulp.LpBinary)
        excess = pulp.LpVariable("excess_sats", lowBound=0, cat=pulp.LpInteger)
        vbytes = pulp.LpVariable("tx_vbytes", lowBound=0, cat=pulp.LpInteger)
        fee = pulp.LpVariable("fee_sats", lowBound=0, cat=pulp.LpInteger)

        input_fees = [self._input_fee(u) for u in self.utxos]
        long_term_fees = [self._long_term_fee(u) for u in self.utxos]
        effective_value = pulp.lpSum(
            [(u.value_sats - f) * x_i for u, f, x_i in zip(self.utxos, input_fees, x)]
        )
        selection_excess = effective_value - p.target_sats - self._fixed_fee()
        cost_of_change = self.cost_of_change()
        min_change = self._min_change()

        # Big-M bounds: whatever is selected, the selection excess lies in
        # [-low, high], and the fee with change, on its ceiling, below max_fee.
        high = max(sum(u.value_sats for u in self.utxos) - p.target_sats, 0)
        low = p.target_sats + self._fixed_fee() + sum(input_fees)
        all_vbytes = with_change.fixed_vbytes() + sum(
            u.input_vbytes for u in self.utxos
        )
        max_fee = math.ceil(p.fee_rate_sat_per_vb * (all_vbytes + 1)) + 1

        # With a change output, the transaction's rounded fee leaves at least
        # the minimum change.
        prob += (vbytes >= with_change.fixed_vbytes() + input_vb_expr), "vbytes_ceil"
        prob += (fee >= p.fee_rate_sat_per_vb * vbytes), "fee_ceil"
        change_relief = (min_change + p.target_sats + max_fee) * (1 - has_change)
        prob += (
            (total_in_expr - p.target_sats - fee >= min_change - change_relief),
            "min_change",
        )

        # Without one, the excess lies in [0, cost of change] and counts as
        # waste; with one, excess is 0.
        prob += (selection_excess >= -low * has_change), "excess_not_negative"
        prob += (
            (selection_excess <= cost_of_change + high * has_change),
            "max_excess",
        )
        prob += (excess >= selection_excess - high * has_change), "excess_counted"

        input_waste = pulp.lpSum(
            [(f - lt) * x_i for f, lt, x_i in zip(input_fees, long_term_fees, x)]
        )
        prob += input_waste + cost_of_change * has_change + excess, "minimise_waste"

        return WasteMILP(prob, x, has_change, excess, fee, vbytes)

    def build_seed(self) -> tuple[pulp.LpProblem, list[pulp.LpVariable]]:
        """
        A quick first pass, as (problem, x_vars): the seed of
        SimpleCoinSelectionModel. Its selections fund a change output of at
        least min_change_sats, so they are valid here too.
        """
        self._validate()
        return self._with_change().build_seed()

    def greedy_seed(self) -> list[UTXO] | None:
        """The stand-in for build_seed() without CBC, for the same reason."""
        self._validate()
        return self._with_change().greedy_seed()
