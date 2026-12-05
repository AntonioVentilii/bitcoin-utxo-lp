from __future__ import annotations

import math

import pytest

from bitcoin_utxo_lp import (
    UTXO,
    BatchCoinSelectionModel,
    BatchSelectionParams,
    Payment,
    SelectionParams,
    SelectionResult,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
    TxSizing,
)

# Sizes of a segwit transaction: 10.5 vB of overhead, P2WPKH outputs of 31 vB
# and P2TR outputs of 43 vB, P2WPKH inputs of 67.75 vB and P2TR inputs of 57.5 vB.
SEGWIT_OVERHEAD_VB = 10.5
P2WPKH_OUTPUT_VB = 31.0
P2TR_OUTPUT_VB = 43.0
P2WPKH_INPUT_VB = 67.75
P2TR_INPUT_VB = 57.5


def _batch_params(
    payments: list[Payment], fee_rate: float, min_change: int = 546
) -> BatchSelectionParams:
    return BatchSelectionParams(
        payments=payments,
        fee_rate_sat_per_vb=fee_rate,
        min_change_sats=min_change,
        base_overhead_vbytes=SEGWIT_OVERHEAD_VB,
        change_output_vbytes=P2WPKH_OUTPUT_VB,
    )


def _assert_invariants(res: SelectionResult, params: BatchSelectionParams) -> None:
    paid = sum(p.amount_sats for p in params.payments)
    assert res.total_input_sats == paid + res.fee_sats + res.change_sats
    assert res.change_sats >= params.min_change_sats
    assert res.fee_sats == math.ceil(params.fee_rate_sat_per_vb * res.tx_vbytes)
    exact_vbytes = (
        params.base_overhead_vbytes
        + sum(p.output_vbytes for p in params.payments)
        + params.change_output_vbytes
        + sum(u.input_vbytes for u in res.selected)
    )
    assert res.tx_vbytes == math.ceil(exact_vbytes)


def test_batch_single_utxo_known_case() -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=10_000, input_vbytes=68.0)
    params = BatchSelectionParams(
        payments=[Payment(2_000, 31.0), Payment(3_000, 43.0)],
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        base_overhead_vbytes=10.0,
        change_output_vbytes=31.0,
    )

    res = SimpleMILPSolver().solve(BatchCoinSelectionModel([utxo], params))

    assert res.selected == (utxo,)
    assert res.tx_vbytes == 183  # 10 + 31 + 43 + 31 + 68
    assert res.fee_sats == 183  # 1 sat/vB
    assert res.change_sats == 4_817  # 10_000 - 5_000 - 183
    assert res.is_optimal


@pytest.mark.parametrize("fee_rate", [1.0, 3.7, 12.3])
def test_batch_needs_two_inputs_at_fractional_fee_rates(fee_rate: float) -> None:
    # The three payments total 90_000 sats: no single coin funds them, and
    # {60k, 40k} is the only pair that does.
    utxos = [
        UTXO(txid=f"{i:064x}", vout=0, value_sats=v, input_vbytes=P2WPKH_INPUT_VB)
        for i, v in enumerate([60_000, 40_000, 25_000, 5_000])
    ]
    params = _batch_params(
        [
            Payment(30_000, P2WPKH_OUTPUT_VB),
            Payment(45_000, P2TR_OUTPUT_VB),
            Payment(15_000, P2WPKH_OUTPUT_VB),
        ],
        fee_rate,
    )

    res = SimpleMILPSolver().solve(BatchCoinSelectionModel(utxos, params))

    assert {u.value_sats for u in res.selected} == {60_000, 40_000}
    assert res.tx_vbytes == math.ceil(10.5 + 31 + 43 + 31 + 31 + 2 * 67.75)
    _assert_invariants(res, params)
    assert res.is_optimal


def test_one_payment_batch_matches_the_single_payment_model() -> None:
    utxos = [
        UTXO(txid=f"{i:064x}", vout=0, value_sats=v, input_vbytes=s)
        for i, (v, s) in enumerate(
            [(50_000, 67.75), (30_000, 57.5), (20_000, 91.0), (8_000, 148.0)]
        )
    ]
    single = SelectionParams(
        target_sats=60_000,
        fee_rate_sat_per_vb=3.7,
        min_change_sats=546,
        sizing=TxSizing(10.5, P2TR_OUTPUT_VB, P2WPKH_OUTPUT_VB),
    )
    batch = _batch_params([Payment(60_000, P2TR_OUTPUT_VB)], 3.7)

    solver = SimpleMILPSolver()
    res_single = solver.solve(SimpleCoinSelectionModel(utxos, single))
    res_batch = solver.solve(BatchCoinSelectionModel(utxos, batch))

    assert res_batch.fee_sats == res_single.fee_sats
    assert res_batch.tx_vbytes == res_single.tx_vbytes
    assert res_batch.change_sats == res_single.change_sats


def test_batch_that_no_selection_can_fund_raises() -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=10_000, input_vbytes=68.0)
    params = _batch_params(
        [Payment(6_000, P2WPKH_OUTPUT_VB), Payment(4_000, P2WPKH_OUTPUT_VB)], 1.0
    )

    with pytest.raises(RuntimeError, match="No solution found"):
        SimpleMILPSolver().solve(BatchCoinSelectionModel([utxo], params))


@pytest.mark.parametrize(
    ("payments", "fee_rate", "message"),
    [
        ([], 1.0, "No payments provided"),
        ([Payment(1_000, 31.0), Payment(0, 31.0)], 1.0, "amount_sats must be > 0"),
        ([Payment(1_000, 31.0)], 0.0, "fee_rate_sat_per_vb must be > 0"),
    ],
)
def test_invalid_batch_raises_value_error(
    payments: list[Payment], fee_rate: float, message: str
) -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=10_000, input_vbytes=68.0)

    with pytest.raises(ValueError, match=message):
        SimpleMILPSolver().solve(
            BatchCoinSelectionModel([utxo], _batch_params(payments, fee_rate))
        )


# An exchange paying five withdrawals out of a pool of mixed coins.
def _hot_wallet_utxos() -> list[UTXO]:
    coins = [
        (2_400_000, P2WPKH_INPUT_VB),
        (1_150_000, P2TR_INPUT_VB),
        (870_000, P2WPKH_INPUT_VB),
        (640_000, P2TR_INPUT_VB),
        (455_000, P2WPKH_INPUT_VB),
        (310_000, P2WPKH_INPUT_VB),
        (288_000, P2TR_INPUT_VB),
        (175_000, P2WPKH_INPUT_VB),
        (152_000, P2TR_INPUT_VB),
        (98_000, P2WPKH_INPUT_VB),
        (64_000, P2WPKH_INPUT_VB),
        (41_000, P2TR_INPUT_VB),
        (23_000, P2WPKH_INPUT_VB),
        (12_500, P2WPKH_INPUT_VB),
    ]
    return [
        UTXO(txid=f"{i:064x}", vout=i % 3, value_sats=v, input_vbytes=s)
        for i, (v, s) in enumerate(coins)
    ]


HOT_WALLET_PAYMENTS = [
    Payment(150_000, P2WPKH_OUTPUT_VB),
    Payment(420_000, P2TR_OUTPUT_VB),
    Payment(75_000, P2WPKH_OUTPUT_VB),
    Payment(1_200_000, P2TR_OUTPUT_VB),
    Payment(260_000, P2WPKH_OUTPUT_VB),
]


def _fees_paying_one_by_one(
    utxos: list[UTXO], params: BatchSelectionParams
) -> list[int]:
    # One transaction per payment, in order; a coin spent by one is gone for
    # the next.
    solver = SimpleMILPSolver()
    remaining = list(utxos)
    fees = []
    for payment in params.payments:
        single = SelectionParams(
            target_sats=payment.amount_sats,
            fee_rate_sat_per_vb=params.fee_rate_sat_per_vb,
            min_change_sats=params.min_change_sats,
            sizing=TxSizing(
                base_overhead_vbytes=params.base_overhead_vbytes,
                recipient_output_vbytes=payment.output_vbytes,
                change_output_vbytes=params.change_output_vbytes,
            ),
        )
        res = solver.solve(SimpleCoinSelectionModel(remaining, single))
        fees.append(res.fee_sats)
        remaining = [u for u in remaining if u not in res.selected]
    return fees


def test_one_batch_costs_less_than_paying_one_by_one() -> None:
    utxos = _hot_wallet_utxos()
    params = _batch_params(HOT_WALLET_PAYMENTS, 12.3)

    batch = SimpleMILPSolver().solve(BatchCoinSelectionModel(utxos, params))
    separate = _fees_paying_one_by_one(utxos, params)

    _assert_invariants(batch, params)
    assert batch.is_optimal
    # The batch spends one coin where the five transactions spend one each:
    # each of the four extra transactions pays its overhead, a change output
    # and an input again, (10.5 + 31 + 57.5) vB at 12.3 sat/vB, over 1_200
    # sats. Measured: 3_555 sats for the batch, 8_562 one by one.
    assert sum(separate) - batch.fee_sats > 4 * 1_200
