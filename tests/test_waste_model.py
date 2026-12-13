from __future__ import annotations

import pulp
import pytest

from bitcoin_utxo_lp import (
    UTXO,
    SelectionParams,
    WasteCoinSelectionModel,
    WasteMILPSolver,
)
from tests.test_unit_simple_model import _default_sizing, _stop_cbc_with

# Every figure below is derived by hand for the 10 / 31 / 31 vbytes sizing,
# 68 vbyte inputs, a long-term rate of 10 sat/vB and a discard rate of
# 3 sat/vB (the model's defaults):
#   long-term fee of one input  = 10 * 68 = 680
#   spending the change later   = 3 * 68  = 204
# and Bitcoin Core's waste: per input (fee now - 680), plus the cost of change
# (31 vB now + 204) or, without change, the excess of the effective value over
# the payment plus the fee of the overhead and recipient (41 vB).
P2WPKH_INPUT_VBYTES = 68.0


def _utxo(index: int, value_sats: int) -> UTXO:
    return UTXO(f"{index:064x}", index, value_sats, P2WPKH_INPUT_VBYTES)


def _model(
    utxos: list[UTXO], target_sats: int, fee_rate: float
) -> WasteCoinSelectionModel:
    return WasteCoinSelectionModel(
        utxos=utxos,
        params=SelectionParams(
            target_sats=target_sats,
            fee_rate_sat_per_vb=fee_rate,
            min_change_sats=546,
            sizing=_default_sizing(),
        ),
        change_spend_vbytes=P2WPKH_INPUT_VBYTES,
    )


def _two_inputs_case(
    fee_rate: float,
) -> tuple[list[UTXO], WasteCoinSelectionModel]:
    """40,000 and 30,000 sats paying 20,000: either input alone funds it."""
    utxos = [_utxo(0, 40_000), _utxo(1, 30_000)]
    return utxos, _model(utxos, target_sats=20_000, fee_rate=fee_rate)


def test_cost_of_change_is_the_output_now_plus_its_spend_later() -> None:
    model = _model([_utxo(0, 40_000)], target_sats=20_000, fee_rate=20.0)

    assert model.cost_of_change() == 20 * 31 + 3 * 68


def test_below_the_long_term_rate_it_consolidates() -> None:
    # At 1 sat/vB an input costs 68 now against 680 later; change costs 235.
    #   one input:   (68 - 680) + 235      = -377
    #   both inputs: 2 * (68 - 680) + 235  = -989
    utxos, model = _two_inputs_case(fee_rate=1.0)

    res = WasteMILPSolver().solve(model)

    assert res.is_optimal
    assert set(res.selected) == set(utxos)
    assert res.fee_sats == 208
    assert res.tx_vbytes == 208
    assert res.change_sats == 70_000 - 20_000 - 208
    evaluation = model.evaluate(res.selected)
    assert evaluation is not None
    assert evaluation.waste_sats == -989


def test_above_the_long_term_rate_it_spends_one_input() -> None:
    # At 20 sat/vB:
    #   one input:   (1360 - 680) + cost of change (620 + 204)  = 1504
    #   both inputs: 2 * (1360 - 680) + 824                      = 2184
    utxos, model = _two_inputs_case(fee_rate=20.0)

    res = WasteMILPSolver().solve(model)

    assert res.is_optimal
    assert len(res.selected) == 1
    assert res.fee_sats == 2800
    evaluation = model.evaluate(res.selected)
    assert evaluation is not None
    assert evaluation.waste_sats == 1504


def test_changeless_when_the_excess_is_within_the_cost_of_change() -> None:
    # 40,000 without change: excess 40,000 - 1360 - target - 820 = 100 <= 824.
    #   waste (1360 - 680) + 100 = 780, against 1504 for 60,000 with change.
    # The miners get 2280: the fee of 109 vB (2180) and the excess.
    utxos = [_utxo(0, 40_000), _utxo(1, 60_000)]
    model = _model(utxos, target_sats=40_000 - 2180 - 100, fee_rate=20.0)

    res = WasteMILPSolver().solve(model)

    assert res.is_optimal
    assert res.selected == (utxos[0],)
    assert res.change_sats == 0
    assert res.tx_vbytes == 109
    assert res.fee_sats == 2180 + 100
    assert res.total_input_sats == model.params.target_sats + res.fee_sats
    evaluation = model.evaluate(res.selected)
    assert evaluation is not None
    assert not evaluation.has_change
    assert evaluation.excess_sats == 100
    assert evaluation.waste_sats == 780


def test_no_changeless_transaction_beyond_the_cost_of_change() -> None:
    # Without change the excess is 900 > 824; with change, 280 < 546 is left.
    utxo = _utxo(0, 40_000)
    model = _model([utxo], target_sats=40_000 - 2180 - 900, fee_rate=20.0)

    assert model.evaluate([utxo]) is None
    with pytest.raises(RuntimeError, match="No solution found"):
        WasteMILPSolver().solve(model)


def test_fractional_fee_rate_rounds_as_the_simple_model() -> None:
    # 3.7 sat/vB, 67.75 vbyte inputs: vbytes ceil(139.75) = 140 with change,
    # ceil(108.75) = 109 without; fees ceil(518.0) = 518 and ceil(403.3) = 404.
    utxo = UTXO("a" * 64, 0, 50_000, 67.75)
    model = _model([utxo], target_sats=20_000, fee_rate=3.7)

    res = WasteMILPSolver().solve(model)

    assert res.is_optimal
    assert res.tx_vbytes == 140
    assert res.fee_sats == 518
    assert res.change_sats == 50_000 - 20_000 - 518


def test_fee_rate_a_hair_above_a_whole_fee_stays_feasible() -> None:
    # 140 vB at 1.000000005 sat/vB is 140.0000007 sats: the fee rounds up to
    # 141, a value a fixed margin below "product + 1" would have excluded.
    utxo = _utxo(0, 1_000)
    model = _model([utxo], target_sats=300, fee_rate=1.000000005)

    res = WasteMILPSolver().solve(model)

    assert res.is_optimal
    assert res.tx_vbytes == 140
    assert res.fee_sats == 141
    assert res.change_sats == 1_000 - 300 - 141


def test_invalid_long_term_rate_raises() -> None:
    model = WasteCoinSelectionModel(
        utxos=[_utxo(0, 40_000)],
        params=SelectionParams(20_000, 5.0, 546, _default_sizing()),
        change_spend_vbytes=P2WPKH_INPUT_VBYTES,
        long_term_fee_rate_sat_per_vb=-1.0,
    )

    with pytest.raises(ValueError, match="long_term_fee_rate_sat_per_vb"):
        WasteMILPSolver().solve(model)


def test_time_limited_selection_is_returned_not_optimal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    utxos, model = _two_inputs_case(fee_rate=20.0)
    _stop_cbc_with(monkeypatch, pulp.LpSolutionIntegerFeasible)

    res = WasteMILPSolver(time_limit_seconds=1).solve(model)

    assert not res.is_optimal
    assert set(res.selected) == set(utxos)
    assert res.fee_sats == 20 * 208
    assert res.change_sats == 70_000 - 20_000 - 20 * 208


def test_time_limit_before_cbc_finds_any_selection_returns_the_greedy_seed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    utxos, model = _two_inputs_case(fee_rate=20.0)
    _stop_cbc_with(monkeypatch, pulp.LpSolutionNoSolutionFound)

    res = WasteMILPSolver(time_limit_seconds=1).solve(model)

    assert not res.is_optimal
    assert res.selected == (utxos[0],)
    assert res.fee_sats == 20 * 140
    assert res.change_sats == 40_000 - 20_000 - 20 * 140
