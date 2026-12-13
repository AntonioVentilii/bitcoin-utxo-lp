from __future__ import annotations

import itertools
import math
import random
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
)
from tests.test_unit_simple_model import _default_sizing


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
    selected = list(itertools.compress(utxos, selected_mask))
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
        selected = list(itertools.compress(utxos, bits))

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
        sizing=_default_sizing(),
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


# A wallet worth hundreds of bitcoin, drawn from a fixed seed: inputs of 1 to
# 500 BTC, so a whole sat is a relative step near 1e-11. Half the targets are
# met by some subset with no change output. On such values CBC's tolerances
# once let both solvers prove a worse selection optimal, or call a feasible
# problem infeasible: through a balance row of values near 1e11 sats, an
# integer change of billions of sats and, in the waste solver, the big-M bounds
# of one problem for both transaction shapes.
def _large_wallet(seed: int) -> tuple[list[UTXO], SelectionParams]:
    rng = random.Random(seed)
    utxos = [
        UTXO(
            f"{i:064x}",
            i,
            rng.randint(10**8, 5 * 10**10),
            rng.choice([57.5, 67.75, 68.0, 91.0, 148.0]),
        )
        for i in range(8)
    ]
    fee_rate = rng.choice([1.1, 3.7, 5.0, 9.99, 12.3, 25.0])
    sizing = TxSizing(
        base_overhead_vbytes=10.5,
        recipient_output_vbytes=rng.choice([31.0, 43.0]),
        change_output_vbytes=rng.choice([31.0, 43.0]),
    )
    if rng.random() < 0.5:
        subset = rng.sample(utxos, rng.randint(1, len(utxos)))
        effective_value = sum(
            u.value_sats - math.ceil(fee_rate * math.ceil(u.input_vbytes))
            for u in subset
        )
        fixed_fee = math.ceil(
            fee_rate
            * math.ceil(sizing.base_overhead_vbytes + sizing.recipient_output_vbytes)
        )
        target = effective_value - fixed_fee - rng.randint(0, 200)
    else:
        target = rng.randint(1, sum(u.value_sats for u in utxos) // 2)
    params = SelectionParams(
        target_sats=target,
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=rng.choice([0, 294, 546]),
        sizing=sizing,
    )
    return utxos, params


# The first 40 wallets, and wallets the fee solver once proved a worse
# selection optimal on: with the balance in one row of values up to 1e11 sats,
# CBC 2.10's preprocessing and cuts dropped the optimum (128: it fixed inputs
# the optimum needs) or, warm-started, its Gomory cuts cut off everything
# better than the seed (212: the seed's fee 3927 against 3827). Among the
# first 40, eight were not proven optimal.
@pytest.mark.parametrize("seed", [*range(40), 72, 105, 122, 128, 169, 179, 194, 212])
def test_exhaustive_least_fee_large_values(seed: int) -> None:
    utxos, params = _large_wallet(seed)
    model = SimpleCoinSelectionModel(utxos=utxos, params=params)
    try:
        best_obj, _best_sel = _best_by_exhaustive_search(params=params, utxos=utxos)
    except RuntimeError:
        # A few wallets cannot pay their target with a change output.
        with pytest.raises(RuntimeError):
            SimpleMILPSolver(time_limit_seconds=10).solve(model)
        return

    res = SimpleMILPSolver(time_limit_seconds=10).solve(model)

    assert res.is_optimal
    assert res.fee_sats == best_obj.fee_sats
    assert res.tx_vbytes == best_obj.tx_vbytes
    assert res.total_input_sats == params.target_sats + res.fee_sats + res.change_sats
