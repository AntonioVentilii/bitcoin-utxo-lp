from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence, TypeAlias

import pulp


@dataclass(frozen=True, slots=True)
class UTXO:
    """A spendable UTXO with known value and estimated input size."""

    txid: str
    vout: int
    value_sats: int
    input_vbytes: float


@dataclass(frozen=True, slots=True)
class TxSizing:
    """
    Transaction sizing constants for a specific transaction template.

    base_overhead_vbytes: version, locktime, input and output counts
    recipient_output_vbytes: the recipient output(s), in total
    change_output_vbytes: the change output
    """

    base_overhead_vbytes: float
    recipient_output_vbytes: float
    change_output_vbytes: float


@dataclass(frozen=True, slots=True)
class SelectionParams:
    """Fixed inputs for one coin-selection run."""

    target_sats: int
    fee_rate_sat_per_vb: float
    min_change_sats: int  # dust / wallet policy threshold
    sizing: TxSizing


@dataclass(frozen=True, slots=True)
class Payment:
    """One recipient of a batch: the sats it receives and the size of its output."""

    amount_sats: int
    output_vbytes: float


@dataclass(frozen=True, slots=True)
class BatchSelectionParams:
    """Fixed inputs for one run paying several recipients plus one change output."""

    payments: Sequence[Payment]
    fee_rate_sat_per_vb: float
    min_change_sats: int  # dust / wallet policy threshold
    base_overhead_vbytes: float
    change_output_vbytes: float


@dataclass(frozen=True, slots=True)
class SelectionResult:
    """Solution returned by the solver."""

    selected: tuple[UTXO, ...]
    change_sats: int
    fee_sats: int
    tx_vbytes: int
    is_optimal: bool  # False when a time limit stopped the search early

    @property
    def total_input_sats(self) -> int:
        return sum(u.value_sats for u in self.selected)

    @property
    def total_output_sats(self) -> int:
        # recipient + change (fee excluded)
        return self.total_input_sats - self.fee_sats


@dataclass(frozen=True, slots=True)
class WasteEvaluation:
    """
    The transaction a selection makes under WasteCoinSelectionModel.

    change_sats is 0 when the transaction has no change output; fee_sats is
    then all the inputs leave above the target, excess_sats (Bitcoin Core's
    excess, given to the miners) included. waste_sats is Bitcoin Core's waste
    metric for it, in whole sats.
    """

    change_sats: int
    excess_sats: int
    fee_sats: int
    tx_vbytes: int
    waste_sats: int

    @property
    def has_change(self) -> bool:
        return self.change_sats > 0


CaseOutcome: TypeAlias = Literal["feasible", "infeasible"]
"""What a saved case expects the simple model to find."""


@dataclass(frozen=True, slots=True)
class SavedCase:
    """One case read from a saved cases file: the inputs of a run and its outcome."""

    utxos: tuple[UTXO, ...]
    params: SelectionParams
    expect: CaseOutcome | None  # None when the file does not say


# The two shapes of problem the models build, so the models and the solver
# that reads them stay in step.
SelectionProblem: TypeAlias = tuple[pulp.LpProblem, list[pulp.LpVariable]]
"""(problem, x_vars): build_seed() and build_changeless()."""

ChangeProblem: TypeAlias = tuple[
    pulp.LpProblem,
    list[pulp.LpVariable],
    pulp.LpAffineExpression,
    pulp.LpVariable,
    pulp.LpVariable,
]
"""
(problem, x_vars, change_expr, fee_var, vbytes_var): build() and
build_with_change().
"""
