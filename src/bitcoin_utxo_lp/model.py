from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import pulp

from .types import UTXO, BatchSelectionParams, SelectionParams, TxSizing


def round_fee_and_vbytes(fee_rate_sat_per_vb: float, vbytes: float) -> tuple[int, int]:
    """
    The fee and the size a wallet pays for `vbytes` at a fee rate, as
    (fee_sats, vbytes): the size rounded up to whole vbytes, then the fee
    rounded up to whole sats. Every fee in the library goes through here.
    """
    vbytes_i = math.ceil(vbytes)
    return math.ceil(float(fee_rate_sat_per_vb) * float(vbytes_i)), vbytes_i


@dataclass(frozen=True, slots=True)
class SimpleCoinSelectionModel:
    """
    Simple model:
      - always includes a change output
      - enforces change >= min_change_sats
      - minimises the integer fee, then the integer vbytes
    """

    utxos: Sequence[UTXO]
    params: SelectionParams

    def fixed_vbytes(self) -> float:
        p = self.params
        return (
            p.sizing.base_overhead_vbytes
            + p.sizing.recipient_output_vbytes
            + p.sizing.change_output_vbytes
        )

    def _validate(self) -> None:
        p = self.params
        if p.target_sats < 0:
            raise ValueError("target_sats must be >= 0")
        if p.min_change_sats < 0:
            raise ValueError("min_change_sats must be >= 0")
        if p.fee_rate_sat_per_vb <= 0:
            raise ValueError("fee_rate_sat_per_vb must be > 0")
        if not self.utxos:
            raise ValueError("No UTXOs provided")

    def _selection_vars(
        self,
    ) -> tuple[list[pulp.LpVariable], pulp.LpAffineExpression, pulp.LpAffineExpression]:
        """Binary x_i per UTXO, with sum(s_i * x_i) and sum(v_i * x_i)."""
        x = [
            pulp.LpVariable(f"x_{i}", lowBound=0, upBound=1, cat=pulp.LpBinary)
            for i in range(len(self.utxos))
        ]
        input_vb_expr = pulp.lpSum(
            [u.input_vbytes * x_i for u, x_i in zip(self.utxos, x, strict=True)]
        )
        total_in_expr = pulp.lpSum(
            [u.value_sats * x_i for u, x_i in zip(self.utxos, x, strict=True)]
        )
        return x, input_vb_expr, total_in_expr

    def build(
        self,
    ) -> tuple[
        pulp.LpProblem,
        list[pulp.LpVariable],
        pulp.LpAffineExpression,
        pulp.LpVariable,
        pulp.LpVariable,
    ]:
        """
        Builds and returns:
          (problem, x_vars, change_expr, fee_var, vbytes_var)
        where x_vars is a list aligned with self.utxos.

        vbytes and fee are integer variables, so the solver optimises the same
        rounded figures that evaluate_fee_and_vbytes reports: the balance is an
        equation between integers and holds for any fee rate. It is written in
        two digits (_balance_in_digits), so the problem is exact to the sat on
        wallets worth hundreds of bitcoin.
        """
        self._validate()
        p = self.params

        prob = pulp.LpProblem("coin_selection_simple", pulp.LpMinimize)
        x, input_vb_expr, _ = self._selection_vars()

        # Both bounded by their values with every UTXO, which no selection
        # exceeds: in a problem that does not push the fee down (the waste
        # model's), free integers drift to sizes where CBC's tolerances blur
        # whole sats.
        max_fee, max_vbytes = self.evaluate_fee_and_vbytes(self.utxos)

        # vbytes = ceil(fixed + sum(s_i * x_i)): minimisation pushes the integer
        # down onto the ceiling.
        vbytes = pulp.LpVariable(
            "tx_vbytes", lowBound=0, upBound=max_vbytes, cat=pulp.LpInteger
        )
        prob += (vbytes >= self.fixed_vbytes() + input_vb_expr), "vbytes_ceil"

        # fee = ceil(feerate * vbytes), same reasoning.
        fee = pulp.LpVariable(
            "fee_sats", lowBound=0, upBound=max_fee, cat=pulp.LpInteger
        )
        prob += (fee >= p.fee_rate_sat_per_vb * vbytes), "fee_ceil"

        change = self._balance_in_digits(prob, x, fee, max_fee)

        # Objective: minimise fee, then vbytes among equal fees. The vbytes
        # weight stays below 1 sat over the whole range, so it never outweighs
        # a whole sat of fee.
        prob += fee + vbytes * (1.0 / (max_vbytes + 1)), "minimise_fee"

        return prob, x, change, fee, vbytes

    def _balance_in_digits(
        self,
        prob: pulp.LpProblem,
        x: Sequence[pulp.LpVariable],
        fee: pulp.LpVariable,
        max_fee: int,
    ) -> pulp.LpAffineExpression:
        """
        Adds sum(v_i * x_i) = target + fee + change, change >= min_change, to
        prob and returns the change.

        Written as one row, the values of a large wallet (up to 1e11 sats) and
        a single sat share it, and CBC 2.10's tolerances, which are absolute
        once it scales the row, lose the sat: it proved worse selections
        optimal and called feasible ones infeasible. So every amount is split
        into two digits of base B, near the square root of the largest, one
        row per digit, and an integer carry moves whole units of B from the
        low row to the high one. No coefficient then exceeds about the square
        root of the largest amount, and the two rows, times 1 and B, add up
        to the balance. The change above min_change is
        B * change_high + change_low, both continuous: the integers in their
        rows keep them whole.
        """
        p = self.params
        required = p.target_sats + p.min_change_sats
        largest = max([required, *(u.value_sats for u in self.utxos)])
        base = 1 << ((largest.bit_length() + 1) // 2)

        def high(amount: int) -> int:
            return amount // base

        def low(amount: int) -> int:
            return amount % base

        # carry = (low inputs - fee - change_low - low required) / base, so
        # these bounds hold for every selection.
        carry = pulp.LpVariable(
            "balance_carry",
            lowBound=-(max_fee // base + 2),
            upBound=sum(low(u.value_sats) for u in self.utxos) // base,
            cat=pulp.LpInteger,
        )
        change_high = pulp.LpVariable("change_high", lowBound=0)
        change_low = pulp.LpVariable("change_low", lowBound=0, upBound=base - 1)

        terms = list(zip(self.utxos, x, strict=True))
        high_in = pulp.lpSum([high(u.value_sats) * x_i for u, x_i in terms])
        low_in = pulp.lpSum([low(u.value_sats) * x_i for u, x_i in terms])
        prob += (high_in + carry - change_high == high(required)), "balance_high"
        prob += (
            (low_in - fee - base * carry - change_low == low(required)),
            "balance_low",
        )

        return base * change_high + change_low + p.min_change_sats

    def build_seed(self) -> tuple[pulp.LpProblem, list[pulp.LpVariable]]:
        """
        Builds a quick first pass for build(), as (problem, x_vars).

        On large UTXO sets CBC can run out of time on build() before finding
        any selection, because of its integer fee and vbytes. This problem has
        only the binaries: the fee stays continuous and the balance keeps a
        margin wide enough to absorb both roundings, so every selection it
        finds is valid for build() and can seed it. It may miss selections
        that need those last few sats, so it never replaces build().
        """
        self._validate()
        p = self.params

        prob = pulp.LpProblem("coin_selection_seed", pulp.LpMinimize)
        x, input_vb_expr, total_in_expr = self._selection_vars()

        prob += (
            (
                total_in_expr - p.fee_rate_sat_per_vb * input_vb_expr
                >= self._seed_requirement_sats()
            ),
            "balance_with_rounding_margin",
        )

        # The rounded fee only grows with the vbytes, so fewer vbytes is a fee
        # no higher.
        prob += input_vb_expr, "minimise_vbytes"

        return prob, x

    def greedy_seed(self) -> list[UTXO] | None:
        """
        A selection that meets build_seed()'s constraint, found without CBC,
        or None when no selection can.

        CBC needs seconds just to presolve build_seed() on a very large set,
        so under a time limit it can stop before finding any selection. This
        takes the UTXOs with the most effective value per vbyte until the
        constraint holds: it is valid for build() for the same reason, fast
        on any set, but not minimal, so it only stands in for build_seed().
        """
        self._validate()
        requirement = self._seed_requirement_sats()
        candidates = [u for u in self.utxos if self._effective_value(u) > 0]
        candidates.sort(key=self._effective_value_per_vbyte, reverse=True)

        selected: list[UTXO] = []
        reached = 0.0
        for utxo in candidates:
            selected.append(utxo)
            reached += self._effective_value(utxo)
            if reached >= requirement:
                return selected
        return None

    def _seed_requirement_sats(self) -> float:
        """
        The sum of effective values a selection needs to be valid for build()
        whatever the rounding. With V the exact vbytes, ceil(V) < V + 1, so the
        rounded fee ceil(feerate * ceil(V)) stays below feerate * V + feerate
        + 1; the inputs' share of feerate * V is already out of their
        effective values.
        """
        p = self.params
        return (
            p.target_sats
            + p.min_change_sats
            + p.fee_rate_sat_per_vb * (self.fixed_vbytes() + 1)
            + 1
        )

    def _effective_value(self, utxo: UTXO) -> float:
        """What a UTXO adds to the balance once its own input is paid for."""
        return utxo.value_sats - self.params.fee_rate_sat_per_vb * utxo.input_vbytes

    def _effective_value_per_vbyte(self, utxo: UTXO) -> float:
        if utxo.input_vbytes <= 0:
            return math.inf
        return self._effective_value(utxo) / utxo.input_vbytes

    def evaluate_fee_and_vbytes(self, selected: Sequence[UTXO]) -> tuple[int, int]:
        """
        Deterministic post-solve computation using integer vbytes (ceil),
        so your library returns consistent, wallet-like figures.
        """
        vbytes = self.fixed_vbytes() + sum((u.input_vbytes for u in selected), 0.0)
        return round_fee_and_vbytes(self.params.fee_rate_sat_per_vb, vbytes)


@dataclass(frozen=True, slots=True)
class BatchCoinSelectionModel:
    """
    Pays several recipients in one transaction, with one change output.

    The size and the balance of the transaction see the payments only through
    their totals, so the problem is the single-payment one for the sum of the
    amounts and of the output vbytes: as_single_payment() builds that model,
    and it gives the batch the same rounding, change and seed guarantees.
    """

    utxos: Sequence[UTXO]
    params: BatchSelectionParams

    def as_single_payment(self) -> SimpleCoinSelectionModel:
        p = self.params
        if not p.payments:
            raise ValueError("No payments provided")
        if any(payment.amount_sats <= 0 for payment in p.payments):
            raise ValueError("Every payment amount_sats must be > 0")
        return SimpleCoinSelectionModel(
            utxos=self.utxos,
            params=SelectionParams(
                target_sats=sum(payment.amount_sats for payment in p.payments),
                fee_rate_sat_per_vb=p.fee_rate_sat_per_vb,
                min_change_sats=p.min_change_sats,
                sizing=TxSizing(
                    base_overhead_vbytes=p.base_overhead_vbytes,
                    recipient_output_vbytes=sum(
                        payment.output_vbytes for payment in p.payments
                    ),
                    change_output_vbytes=p.change_output_vbytes,
                ),
            ),
        )
