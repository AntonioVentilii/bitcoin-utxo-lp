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

    def with_change_model(self) -> SimpleCoinSelectionModel:
        """
        The simple model of the transaction with a change output, which holds
        at least one sat whatever min_change_sats allows.
        """
        params = replace(self.params, min_change_sats=self._min_change())
        return SimpleCoinSelectionModel(utxos=self.utxos, params=params)

    def _without_change(self) -> SimpleCoinSelectionModel:
        sizing = replace(self.params.sizing, change_output_vbytes=0.0)
        return SimpleCoinSelectionModel(
            utxos=self.utxos, params=replace(self.params, sizing=sizing)
        )

    def _validate(self) -> None:
        # The parameters as given: with_change_model() raises min_change_sats.
        SimpleCoinSelectionModel(utxos=self.utxos, params=self.params)._validate()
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

        fee, vbytes = self.with_change_model().evaluate_fee_and_vbytes(selected)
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

    def build_with_change(
        self,
    ) -> tuple[
        pulp.LpProblem,
        list[pulp.LpVariable],
        pulp.LpVariable,
        pulp.LpVariable,
        pulp.LpVariable,
    ]:
        """
        The exact problem for transactions with a change output, as
        (problem, x_vars, change_var, fee_var, vbytes_var): the constraints of
        with_change_model().build(), whose rounded fee leaves at least the
        minimum change, with the waste as objective. Its value is the waste.
        """
        self._validate()
        with_change = self.with_change_model()
        prob, x, change, fee, vbytes = with_change.build()

        # The change is continuous here, whole through the balance: as an
        # integer of billions of sats, CBC's integrality tolerance blurs its
        # last sats, and it proved worse selections optimal or called feasible
        # ones infeasible. The fee is no longer minimised, so bound it and the
        # size by their values with every UTXO: left free, they drift to sizes
        # where the same tolerances blur whole sats.
        change.cat = pulp.LpContinuous
        all_vbytes = with_change.fixed_vbytes() + sum(
            u.input_vbytes for u in self.utxos
        )
        fee.upBound, vbytes.upBound = round_fee_and_vbytes(
            self.params.fee_rate_sat_per_vb, all_vbytes
        )

        prob.setObjective(self._input_waste(x) + self.cost_of_change())
        return prob, x, change, fee, vbytes

    def build_changeless(self) -> tuple[pulp.LpProblem, list[pulp.LpVariable]]:
        """
        The exact problem for transactions without a change output, as
        (problem, x_vars): the excess lies between 0 and the cost of change
        and goes to the miners. Every coefficient is a whole number of sats,
        as evaluate() computes them. Its value is the waste.
        """
        self._validate()
        p = self.params
        prob = pulp.LpProblem("coin_selection_changeless", pulp.LpMinimize)
        x, _, _ = self.with_change_model()._selection_vars()

        effective_value = pulp.lpSum(
            [(u.value_sats - self._input_fee(u)) * x_i for u, x_i in zip(self.utxos, x)]
        )
        # One variable bounded by the window, not the same sum bounded twice:
        # CBC 2.10's preprocessing can call that pair of rows infeasible when
        # a selection fits between them. Whole for whole-number selections.
        excess = pulp.LpVariable(
            "excess_sats", lowBound=0, upBound=self.cost_of_change()
        )
        prob += (
            (excess == effective_value - p.target_sats - self._fixed_fee()),
            "excess",
        )

        prob.setObjective(self._input_waste(x) + excess)
        return prob, x

    def _input_waste(self, x: Sequence[pulp.LpVariable]) -> pulp.LpAffineExpression:
        return pulp.lpSum(
            [
                (self._input_fee(u) - self._long_term_fee(u)) * x_i
                for u, x_i in zip(self.utxos, x)
            ]
        )

    def build_seed(self) -> tuple[pulp.LpProblem, list[pulp.LpVariable]]:
        """
        A quick first pass, as (problem, x_vars): the seed of
        SimpleCoinSelectionModel. Its selections fund a change output of at
        least min_change_sats, so they are valid here too.
        """
        self._validate()
        return self.with_change_model().build_seed()

    def greedy_seed(self) -> list[UTXO] | None:
        """The stand-in for build_seed() without CBC, for the same reason."""
        self._validate()
        return self.with_change_model().greedy_seed()
