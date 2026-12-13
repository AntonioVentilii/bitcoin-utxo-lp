"""
The waste solver against every subset: Bitcoin Core's waste, written out again
here from its definition, is least for the solver's selection.
"""

from __future__ import annotations

import itertools
import math

import pytest

from bitcoin_utxo_lp import (
    UTXO,
    SelectionParams,
    SelectionResult,
    TxSizing,
    WasteCoinSelectionModel,
    WasteMILPSolver,
)
from tests.test_optimality_exhaustive import _large_wallet
from tests.test_unit_simple_model import _default_sizing

# Bitcoin Core's waste, written out again from its definition so the test does
# not lean on the model: per input, its fee now minus its fee at the long-term
# rate; plus the cost of change with a change output, or the excess without.
LONG_TERM_RATE = 10.0
DISCARD_RATE = 3.0
RATES = (LONG_TERM_RATE, DISCARD_RATE)
CHANGE_SPEND_VBYTES = 68.0


def _waste_by_hand(
    params: SelectionParams,
    selected: list[UTXO],
    long_term_rate: float = LONG_TERM_RATE,
    discard_rate: float = DISCARD_RATE,
) -> int | None:
    rate = params.fee_rate_sat_per_vb
    sizing = params.sizing
    fixed = sizing.base_overhead_vbytes + sizing.recipient_output_vbytes
    total_in = sum(u.value_sats for u in selected)

    def fee(fee_rate: float, vbytes: float) -> int:
        return math.ceil(fee_rate * math.ceil(vbytes))

    input_waste = sum(
        fee(rate, u.input_vbytes) - fee(long_term_rate, u.input_vbytes)
        for u in selected
    )
    cost_of_change = fee(rate, sizing.change_output_vbytes) + fee(
        discard_rate, CHANGE_SPEND_VBYTES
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


def _least_waste_by_hand(
    params: SelectionParams, utxos: list[UTXO], rates: tuple[float, float]
) -> int:
    """The least waste over every subset of `utxos`, each by _waste_by_hand."""
    wastes = [
        _waste_by_hand(params, list(itertools.compress(utxos, bits)), *rates)
        for bits in itertools.product([False, True], repeat=len(utxos))
    ]
    return min(w for w in wastes if w is not None)


def _solve_waste(
    params: SelectionParams, utxos: list[UTXO], rates: tuple[float, float]
) -> SelectionResult:
    model = WasteCoinSelectionModel(
        utxos=utxos,
        params=params,
        change_spend_vbytes=CHANGE_SPEND_VBYTES,
        long_term_fee_rate_sat_per_vb=rates[0],
        discard_fee_rate_sat_per_vb=rates[1],
    )
    return WasteMILPSolver(time_limit_seconds=10).solve(model)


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
        sizing=_default_sizing(),
    )
    best = _least_waste_by_hand(params, utxos, RATES)

    res = _solve_waste(params, utxos, RATES)

    assert res.is_optimal
    assert _waste_by_hand(params, list(res.selected)) == best
    assert res.total_input_sats == target_sats + res.fee_sats + res.change_sats


# Long-term and discard rates other than the defaults, so a model that ignored
# them would fail.
@pytest.mark.parametrize("seed", range(40))
def test_exhaustive_least_waste_large_values(seed: int) -> None:
    utxos, params = _large_wallet(seed)
    rates = (7.0, 2.0)
    best = _least_waste_by_hand(params, utxos, rates)

    res = _solve_waste(params, utxos, rates)

    assert res.is_optimal
    assert _waste_by_hand(params, list(res.selected), *rates) == best
    assert res.total_input_sats == params.target_sats + res.fee_sats + res.change_sats


# Instances CBC once solved wrong, each a selection a step from the optimum:
# - CBC 2.10, warm-started from the seed (waste 514), cut off the optimum 511
#   at the root and stopped as "Optimal";
# - CBC 2.10's preprocessing called the changeless window infeasible when it
#   was written as the same sum bounded twice; UTXOs 1 and 6 fit it (374).
@pytest.mark.parametrize(
    ("inputs", "params", "best"),
    [
        (
            [
                (864_655, 67.75),
                (771_161, 148.0),
                (383_873, 148.0),
                (861_928, 68.0),
                (343_465, 57.5),
                (676_621, 57.5),
                (702_769, 100.0),
                (878_858, 57.5),
            ],
            SelectionParams(
                target_sats=819_147,
                fee_rate_sat_per_vb=9.99,
                min_change_sats=546,
                sizing=TxSizing(10.5, 31.0, 31.0),
            ),
            511,
        ),
        (
            [
                (468_754, 68.0),
                (353_488, 68.0),
                (374_182, 100.0),
                (103_951, 148.0),
                (941_137, 57.5),
                (409_509, 91.0),
                (512_614, 68.0),
                (523_785, 57.5),
                (785_863, 91.0),
            ],
            SelectionParams(
                target_sats=863_938,
                fee_rate_sat_per_vb=10.0,
                min_change_sats=294,
                sizing=TxSizing(11.0, 32.0, 43.0),
            ),
            374,
        ),
    ],
)
def test_exhaustive_least_waste_cases_cbc_once_got_wrong(
    inputs: list[tuple[int, float]], params: SelectionParams, best: int
) -> None:
    utxos = [UTXO(f"{i:064x}", i, v, vb) for i, (v, vb) in enumerate(inputs)]
    assert _least_waste_by_hand(params, utxos, RATES) == best

    res = _solve_waste(params, utxos, RATES)

    assert res.is_optimal
    assert _waste_by_hand(params, list(res.selected)) == best
