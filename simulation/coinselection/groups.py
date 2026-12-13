"""
Output groups, selection results, fees, change and waste, as
src/wallet/coinselection.h and coinselection.cpp define them, with the
constants they and policy.h use. Part of the MIT port (see __init__.py).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from enum import StrEnum

from bitcoin_utxo_lp import UTXO

# coinselection.cpp: the attempts BnB and CoinGrinder make before giving up.
TOTAL_TRIES = 100_000
# coinselection.h: bounds of the random change target.
CHANGE_LOWER = 50_000
CHANGE_UPPER = 1_000_000
WITNESS_SCALE_FACTOR = 4
# policy.h
MAX_STANDARD_TX_WEIGHT = 400_000
DUST_RELAY_TX_FEE = 3_000
# The lowest fee rate the wallet pays.
DEFAULT_MIN_RELAY_TX_FEE = 1_000
# consensus/amount.h
MAX_MONEY = 21_000_000 * 100_000_000
# wallet.h: the long-term fee rate estimate (-consolidatefeerate).
DEFAULT_CONSOLIDATE_FEERATE = 10_000

# Sizes of a P2WPKH wallet, in vbytes, as Core estimates them for a maximum
# size signature.
P2WPKH_INPUT_VBYTES = 68
P2WPKH_OUTPUT_VBYTES = 31
# policy.cpp GetDustThreshold: the output plus the 67 vbytes that spend a
# witness output.
P2WPKH_DUST_VBYTES = P2WPKH_OUTPUT_VBYTES + 67
# spend.cpp: version, locktime and the input count, plus the output count.
TX_HEADER_VBYTES = 10 + 1


class SelectionAlgorithm(StrEnum):
    """Names as GetAlgorithmName gives them; LARGEST_FIRST is not Core's."""

    BNB = "bnb"
    KNAPSACK = "knapsack"
    SRD = "srd"
    CG = "cg"
    LARGEST_FIRST = "largest_first"


def fee_for(feerate: int, vbytes: int) -> int:
    """
    CFeeRate::GetFee: the fee for a size, rounded up, at least 1 sat. Since
    v27 Core rounds up (std::ceil); older versions truncated.
    """
    fee = -(-feerate * vbytes // 1000)
    if fee == 0 and vbytes != 0 and feerate > 0:
        return 1
    return fee


@dataclass(frozen=True, slots=True)
class OutputGroup:
    """OutputGroup holding a single coin."""

    utxo: UTXO
    input_bytes: int
    fee: int
    long_term_fee: int

    @classmethod
    def from_utxo(
        cls, utxo: UTXO, effective_feerate: int, long_term_feerate: int
    ) -> OutputGroup:
        input_bytes = math.ceil(utxo.input_vbytes)
        return cls(
            utxo=utxo,
            input_bytes=input_bytes,
            fee=fee_for(effective_feerate, input_bytes),
            long_term_fee=fee_for(long_term_feerate, input_bytes),
        )

    @property
    def effective_value(self) -> int:
        return self.utxo.value_sats - self.fee

    @property
    def weight(self) -> int:
        return self.input_bytes * WITNESS_SCALE_FACTOR


@dataclass(frozen=True, slots=True)
class CoreSelection:
    """SelectionResult: the groups an algorithm picked for a selection target."""

    groups: tuple[OutputGroup, ...]
    target: int
    algorithm: SelectionAlgorithm
    # False when CoinGrinder stopped at TOTAL_TRIES before exhausting the search.
    completed: bool = True

    @property
    def selected_value(self) -> int:
        return sum(g.utxo.value_sats for g in self.groups)

    @property
    def selected_effective_value(self) -> int:
        return sum(g.effective_value for g in self.groups)

    @property
    def weight(self) -> int:
        return sum(g.weight for g in self.groups)


def generate_change_target(
    payment_value: int, change_fee: int, rng: random.Random
) -> int:
    """GenerateChangeTarget: a random change budget for Knapsack and CoinGrinder."""
    if payment_value <= CHANGE_LOWER // 2:
        return change_fee + CHANGE_LOWER
    upper_bound = min(payment_value * 2, CHANGE_UPPER)
    return change_fee + rng.randrange(upper_bound - CHANGE_LOWER) + CHANGE_LOWER


def get_change(
    selection: CoreSelection, min_viable_change: int, change_fee: int
) -> int:
    """SelectionResult::GetChange: the change to create, 0 when below viable."""
    change = selection.selected_effective_value - selection.target - change_fee
    return 0 if change < min_viable_change else change


def waste(
    selection: CoreSelection,
    min_viable_change: int,
    change_cost: int,
    change_fee: int,
) -> int:
    """
    SelectionResult::RecalculateWaste: the cost of spending the inputs now
    rather than at the long-term fee rate, plus the cost of the change output
    or, without one, the excess given to the miners.
    """
    total = sum(g.fee - g.long_term_fee for g in selection.groups)
    if get_change(selection, min_viable_change, change_fee):
        return total + change_cost
    return total + selection.selected_effective_value - selection.target


def descending(group: OutputGroup) -> tuple[int, int]:
    # coinselection.cpp `descending`: lower waste first on tied values.
    return (-group.effective_value, group.fee - group.long_term_fee)


def descending_effval_weight(group: OutputGroup) -> tuple[int, int]:
    return (-group.effective_value, group.weight)
