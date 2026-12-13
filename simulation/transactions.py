"""
The simulated transactions: P2WPKH, built from a payment's inputs with the
library's fee formula (SimpleCoinSelectionModel.evaluate_fee_and_vbytes), the
same way for every algorithm.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import TYPE_CHECKING, Sequence

from bitcoin_utxo_lp import UTXO, SelectionParams, SimpleCoinSelectionModel, TxSizing
from simulation.coinselection.groups import (
    MAX_STANDARD_TX_WEIGHT,
    P2WPKH_OUTPUT_VBYTES,
    WITNESS_SCALE_FACTOR,
)

if TYPE_CHECKING:
    # Only for the annotation: selectors imports this module's WITH_CHANGE.
    from simulation.selectors import Choice

# Version, locktime, the two counts and the segwit marker and flag (2 WU).
P2WPKH_TX_OVERHEAD_VBYTES = 10.5
WITH_CHANGE = TxSizing(
    base_overhead_vbytes=P2WPKH_TX_OVERHEAD_VBYTES,
    recipient_output_vbytes=P2WPKH_OUTPUT_VBYTES,
    change_output_vbytes=P2WPKH_OUTPUT_VBYTES,
)
CHANGELESS = dataclasses.replace(WITH_CHANGE, change_output_vbytes=0.0)


@dataclass(frozen=True, slots=True)
class Transaction:
    inputs: tuple[UTXO, ...]
    fee_sats: int
    # 0 when the transaction has no change output.
    change_sats: int


def _standard_fee(
    inputs: Sequence[UTXO], payment_sats: int, feerate: int, sizing: TxSizing
) -> int | None:
    """The fee, or None when the transaction is over Core's standard weight."""
    model = SimpleCoinSelectionModel(
        utxos=list(inputs),
        params=SelectionParams(
            target_sats=payment_sats,
            fee_rate_sat_per_vb=feerate / 1000,
            min_change_sats=0,
            sizing=sizing,
        ),
    )
    fee, vbytes = model.evaluate_fee_and_vbytes(inputs)
    if vbytes * WITNESS_SCALE_FACTOR > MAX_STANDARD_TX_WEIGHT:
        return None
    return fee


def _with_change(
    inputs: Sequence[UTXO], payment_sats: int, feerate: int, min_viable_change: int
) -> Transaction | None:
    total = sum(u.value_sats for u in inputs)
    fee = _standard_fee(inputs, payment_sats, feerate, WITH_CHANGE)
    if fee is not None and total - payment_sats - fee >= min_viable_change:
        return Transaction(tuple(inputs), fee, total - payment_sats - fee)
    return None


def _changeless(
    inputs: Sequence[UTXO], payment_sats: int, feerate: int
) -> Transaction | None:
    total = sum(u.value_sats for u in inputs)
    fee = _standard_fee(inputs, payment_sats, feerate, CHANGELESS)
    if fee is not None and total - payment_sats >= fee:
        return Transaction(tuple(inputs), total - payment_sats, 0)
    return None


def build_transaction(
    inputs: Sequence[UTXO], payment_sats: int, feerate: int, min_viable_change: int
) -> Transaction | None:
    """
    The payment funded by `inputs`, or None when they cannot pay its fee or
    would make a transaction over Core's standard weight.
    """
    return _with_change(
        inputs, payment_sats, feerate, min_viable_change
    ) or _changeless(inputs, payment_sats, feerate)


def transaction_for(
    choice: Choice, payment_sats: int, feerate: int, min_viable_change: int
) -> Transaction | None:
    """The transaction of a choice: its own change decision, if it made one."""
    if choice.has_change is None:
        return build_transaction(
            choice.inputs, payment_sats, feerate, min_viable_change
        )
    if choice.has_change:
        return _with_change(choice.inputs, payment_sats, feerate, min_viable_change)
    return _changeless(choice.inputs, payment_sats, feerate)
