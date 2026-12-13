from bitcoin_utxo_lp import (
    UTXO,
    SelectionParams,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
)
from tests.test_unit_simple_model import _default_sizing


def test_single_utxo_simple_case() -> None:
    utxos = [
        UTXO("a" * 64, 0, 1_000, 68.0),
    ]

    params = SelectionParams(
        target_sats=300,
        fee_rate_sat_per_vb=1.0,
        min_change_sats=1,
        sizing=_default_sizing(),
    )

    result = SimpleMILPSolver().solve(
        SimpleCoinSelectionModel(utxos=utxos, params=params)
    )

    assert result.fee_sats > 0
    assert result.change_sats >= params.min_change_sats
    assert result.total_input_sats == 1_000
