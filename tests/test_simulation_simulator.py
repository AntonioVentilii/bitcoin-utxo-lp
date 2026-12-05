from __future__ import annotations

import pytest

from bitcoin_utxo_lp import UTXO
from simulation.feerates import load_feerates
from simulation.report import main
from simulation.scenarios import (
    SCENARIOS,
    Scenario,
    Step,
    StepKind,
    generate_scenario,
)
from simulation.simulator import build_transaction, selectors, simulate

_MIN_VIABLE_CHANGE = 294  # Core's at its 3 sat/vB discard rate


def _utxo(value: int) -> UTXO:
    return UTXO(txid="a" * 64, vout=0, value_sats=value, input_vbytes=68.0)


def test_build_transaction_keeps_viable_change() -> None:
    # 10.5 + 31 + 31 + 68 = 140.5, so 141 vbytes at 1 sat/vB.
    tx = build_transaction([_utxo(100_000)], 50_000, 1_000, _MIN_VIABLE_CHANGE)

    assert tx is not None
    assert tx.fee_sats == 141
    assert tx.change_sats == 49_859


def test_build_transaction_gives_small_change_to_the_miners() -> None:
    # 259 sats of change would be below 294: without it the fee is the 400 left.
    tx = build_transaction([_utxo(50_400)], 50_000, 1_000, _MIN_VIABLE_CHANGE)

    assert tx is not None
    assert tx.change_sats == 0
    assert tx.fee_sats == 400


def test_build_transaction_rejects_inputs_that_cannot_pay_the_fee() -> None:
    # 50 sats left, and even without change the transaction needs 110.
    assert build_transaction([_utxo(50_050)], 50_000, 1_000, 294) is None


def test_every_algorithm_conserves_value_on_every_scenario() -> None:
    feerates = load_feerates()
    for spec in SCENARIOS:
        scenario = generate_scenario(spec, feerates, events=60, seed=2)
        deposits = sum(
            s.amount_sats for s in scenario.steps if s.kind == StepKind.DEPOSIT
        )
        payments = sum(
            s.amount_sats for s in scenario.steps if s.kind == StepKind.PAYMENT
        )
        for selector in selectors(milp_time_limit_seconds=10):
            result = simulate(scenario, selector)

            assert result.failures == 0
            assert len(result.payments) == scenario.payments
            left = sum(u.value_sats for u in result.final_utxos)
            assert deposits == payments + result.total_fees + left


def test_the_milp_proves_its_selections_and_core_finds_a_changeless_one() -> None:
    feerate = 20_000
    steps = (
        Step(StepKind.DEPOSIT, 500_000, feerate),
        Step(StepKind.DEPOSIT, 201_360, feerate),
        # Pays exactly what 201_360 brings at 20 sat/vB: Core's BnB match.
        Step(StepKind.PAYMENT, 199_160, feerate),
    )
    scenario = Scenario(spec=SCENARIOS[0], seed=1, steps=steps)
    by_name = {s.name: s for s in selectors(milp_time_limit_seconds=10)}

    core = simulate(scenario, by_name["Core wallet (waste choice)"])
    milp = simulate(scenario, by_name["MILP (bitcoin-utxo-lp)"])

    assert core.changeless == 1
    assert milp.changeless == 0
    assert milp.can_prove and milp.proven_optimal == 1
    assert not core.can_prove


def test_report_prints_a_row_per_algorithm(capsys: pytest.CaptureFixture[str]) -> None:
    main(["--events", "40", "--scenario", "payouts"])

    out = capsys.readouterr().out
    rows = [line for line in out.splitlines() if line.startswith("| ")]
    assert len(rows) == 1 + len(selectors(10))
