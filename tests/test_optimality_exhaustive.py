from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import pytest

from bitcoin_utxo_lp import (
    UTXO,
    BatchCoinSelectionModel,
    BatchSelectionParams,
    Payment,
    SelectionParams,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
    TxSizing,
    WasteCoinSelectionModel,
    WasteMILPSolver,
)


@dataclass(frozen=True, slots=True)
class Objective:
    fee_sats: int
    tx_vbytes: int


def _evaluate_objective(
    *,
    params: SelectionParams,
    utxos: list[UTXO],
    selected_mask: list[bool],
) -> Objective | None:
    selected = [u for u, take in zip(utxos, selected_mask) if take]
    if not selected:
        return None

    # Simple model ALWAYS includes change output.
    fixed_vb = (
        params.sizing.base_overhead_vbytes
        + params.sizing.recipient_output_vbytes
        + params.sizing.change_output_vbytes
    )
    vbytes = fixed_vb + sum(u.input_vbytes for u in selected)
    tx_vbytes = math.ceil(vbytes)
    fee_sats = math.ceil(params.fee_rate_sat_per_vb * tx_vbytes)

    total_in = sum(u.value_sats for u in selected)
    change = total_in - params.target_sats - fee_sats

    if change < params.min_change_sats:
        return None
    if total_in != params.target_sats + fee_sats + change:
        return None

    return Objective(fee_sats=fee_sats, tx_vbytes=tx_vbytes)


def _best_by_exhaustive_search(
    *,
    params: SelectionParams,
    utxos: list[UTXO],
) -> tuple[Objective, list[UTXO]]:
    best_obj: Objective | None = None
    best_sel: list[UTXO] | None = None

    for bits in itertools.product([False, True], repeat=len(utxos)):
        obj = _evaluate_objective(params=params, utxos=utxos, selected_mask=list(bits))
        if obj is None:
            continue
        selected = [u for u, take in zip(utxos, bits) if take]

        if best_obj is None:
            best_obj, best_sel = obj, selected
            continue

        # Primary objective: minimise fee
        if obj.fee_sats < best_obj.fee_sats:
            best_obj, best_sel = obj, selected
            continue

        # Tie-breaker:
        # fewer vbytes (equivalently fewer inputs) is a reasonable stable tie-break
        if obj.fee_sats == best_obj.fee_sats and obj.tx_vbytes < best_obj.tx_vbytes:
            best_obj, best_sel = obj, selected

    if best_obj is None or best_sel is None:
        raise RuntimeError("No feasible subset found for exhaustive check")
    return best_obj, best_sel


# Fractional fee rates and input sizes (P2WPKH is 67.75 vB) are the usual case
# in practice: the model must stay feasible and optimal with them.
@pytest.mark.parametrize(
    ("fee_rate", "p2wpkh_vbytes"),
    [(3.0, 68.0), (3.7, 67.75), (12.3, 67.75), (0.5, 67.75)],
)
def test_exhaustive_optimality_small_instance(
    fee_rate: float, p2wpkh_vbytes: float
) -> None:
    utxos = [
        UTXO("a" * 64, 0, 40_000, p2wpkh_vbytes),
        UTXO("b" * 64, 1, 30_000, p2wpkh_vbytes),
        UTXO("c" * 64, 2, 25_000, 58.0),
        UTXO("d" * 64, 3, 12_000, 91.0),
        UTXO("e" * 64, 4, 60_000, p2wpkh_vbytes),
        UTXO("f" * 64, 5, 15_000, 148.0),
        UTXO("0" * 64, 6, 18_000, p2wpkh_vbytes),
        UTXO("1" * 64, 7, 22_000, 58.0),
        UTXO("2" * 64, 8, 9_000, 91.0),
        UTXO("3" * 64, 9, 50_000, p2wpkh_vbytes),
    ]

    params = SelectionParams(
        target_sats=95_000,
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=546,
        sizing=TxSizing(
            base_overhead_vbytes=10.0,
            recipient_output_vbytes=31.0,
            change_output_vbytes=31.0,
        ),
    )

    best_obj, _best_sel = _best_by_exhaustive_search(params=params, utxos=utxos)

    res = SimpleMILPSolver(time_limit_seconds=10).solve(
        SimpleCoinSelectionModel(utxos=utxos, params=params)
    )

    assert res.is_optimal
    assert res.fee_sats == best_obj.fee_sats
    assert res.tx_vbytes == best_obj.tx_vbytes


# A batch transaction has the overhead, every payment output, the change
# output and the inputs; its balance pays every amount. So its best selection
# is the best single payment of the summed amounts through outputs of the
# summed size.
@pytest.mark.parametrize(
    "payments",
    [
        [Payment(70_000, 31.0), Payment(45_000, 43.0)],
        [Payment(30_000, 31.0), Payment(52_000, 43.0), Payment(18_500, 32.0)],
    ],
)
@pytest.mark.parametrize("fee_rate", [3.0, 3.7, 12.3, 0.5])
def test_exhaustive_optimality_batch(payments: list[Payment], fee_rate: float) -> None:
    utxos = [
        UTXO("a" * 64, 0, 55_000, 67.75),
        UTXO("b" * 64, 1, 38_000, 57.5),
        UTXO("c" * 64, 2, 71_000, 67.75),
        UTXO("d" * 64, 3, 9_500, 91.0),
        UTXO("e" * 64, 4, 26_000, 57.5),
        UTXO("f" * 64, 5, 44_000, 148.0),
        UTXO("0" * 64, 6, 17_000, 67.75),
        UTXO("1" * 64, 7, 63_000, 57.5),
        UTXO("2" * 64, 8, 12_000, 67.75),
        UTXO("3" * 64, 9, 31_000, 91.0),
    ]
    params = BatchSelectionParams(
        payments=payments,
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=546,
        base_overhead_vbytes=10.5,
        change_output_vbytes=31.0,
    )
    as_one_payment = SelectionParams(
        target_sats=sum(p.amount_sats for p in payments),
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=546,
        sizing=TxSizing(
            base_overhead_vbytes=10.5,
            recipient_output_vbytes=sum(p.output_vbytes for p in payments),
            change_output_vbytes=31.0,
        ),
    )

    best_obj, _best_sel = _best_by_exhaustive_search(params=as_one_payment, utxos=utxos)

    res = SimpleMILPSolver(time_limit_seconds=10).solve(
        BatchCoinSelectionModel(utxos=utxos, params=params)
    )

    assert res.is_optimal
    assert res.fee_sats == best_obj.fee_sats
    assert res.tx_vbytes == best_obj.tx_vbytes


# Bitcoin Core's waste, written out again from its definition so the test does
# not lean on the model: per input, its fee now minus its fee at the long-term
# rate; plus the cost of change with a change output, or the excess without.
LONG_TERM_RATE = 10.0
DISCARD_RATE = 3.0
CHANGE_SPEND_VBYTES = 68.0


def _waste_by_hand(params: SelectionParams, selected: list[UTXO]) -> int | None:
    rate = params.fee_rate_sat_per_vb
    sizing = params.sizing
    fixed = sizing.base_overhead_vbytes + sizing.recipient_output_vbytes
    total_in = sum(u.value_sats for u in selected)

    def fee(fee_rate: float, vbytes: float) -> int:
        return math.ceil(fee_rate * math.ceil(vbytes))

    input_waste = sum(
        fee(rate, u.input_vbytes) - fee(LONG_TERM_RATE, u.input_vbytes)
        for u in selected
    )
    cost_of_change = fee(rate, sizing.change_output_vbytes) + fee(
        DISCARD_RATE, CHANGE_SPEND_VBYTES
    )
    effective_value = sum(u.value_sats - fee(rate, u.input_vbytes) for u in selected)
    excess = effective_value - params.target_sats - fee(rate, fixed)

    wastes = []
    if 0 <= excess <= cost_of_change:
        wastes.append(input_waste + excess)
    tx_fee = fee(
        rate,
        fixed + sizing.change_output_vbytes + sum(u.input_vbytes for u in selected),
    )
    if total_in - params.target_sats - tx_fee >= max(params.min_change_sats, 1):
        wastes.append(input_waste + cost_of_change)
    return min(wastes, default=None)


# Below the long-term rate the least waste spends every input, with change.
# Above it, it has no change output for 95,000 (at 12.3 and 25 sat/vB) and
# 69,050 (at 12.3), and one for 47,600.
@pytest.mark.parametrize("fee_rate", [1.0, 3.7, 12.3, 25.0])
@pytest.mark.parametrize("target_sats", [95_000, 69_050, 47_600])
def test_exhaustive_least_waste_small_instance(
    fee_rate: float, target_sats: int
) -> None:
    utxos = [
        UTXO("a" * 64, 0, 40_000, 67.75),
        UTXO("b" * 64, 1, 30_000, 67.75),
        UTXO("c" * 64, 2, 25_000, 58.0),
        UTXO("d" * 64, 3, 12_000, 91.0),
        UTXO("e" * 64, 4, 60_000, 67.75),
        UTXO("f" * 64, 5, 15_000, 148.0),
        UTXO("0" * 64, 6, 18_000, 67.75),
        UTXO("1" * 64, 7, 22_000, 58.0),
        UTXO("2" * 64, 8, 9_000, 91.0),
        UTXO("3" * 64, 9, 50_000, 67.75),
    ]
    params = SelectionParams(
        target_sats=target_sats,
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=546,
        sizing=TxSizing(
            base_overhead_vbytes=10.0,
            recipient_output_vbytes=31.0,
            change_output_vbytes=31.0,
        ),
    )
    wastes = [
        _waste_by_hand(params, [u for u, take in zip(utxos, bits) if take])
        for bits in itertools.product([False, True], repeat=len(utxos))
    ]
    best = min(w for w in wastes if w is not None)

    model = WasteCoinSelectionModel(
        utxos=utxos,
        params=params,
        change_spend_vbytes=CHANGE_SPEND_VBYTES,
        long_term_fee_rate_sat_per_vb=LONG_TERM_RATE,
        discard_fee_rate_sat_per_vb=DISCARD_RATE,
    )
    res = WasteMILPSolver(time_limit_seconds=10).solve(model)

    assert res.is_optimal
    assert _waste_by_hand(params, list(res.selected)) == best
    assert res.total_input_sats == target_sats + res.fee_sats + res.change_sats
