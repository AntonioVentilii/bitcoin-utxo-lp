from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Sequence

import pytest

from bitcoin_utxo_lp import UTXO
from simulation.coinselection.spend import CoinSelectionParams
from simulation.feerates import load_feerates
from simulation.report import main
from simulation.scenarios import (
    SCENARIOS,
    Scenario,
    Step,
    StepKind,
    generate_scenario,
)
from simulation.selectors import Choice, WasteMILPSelector, selectors
from simulation.simulator import simulate
from simulation.transactions import build_transaction, transaction_for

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


def test_build_transaction_rejects_a_non_standard_weight() -> None:
    # 1,500 inputs of 68 vbytes weigh 408,000 WU, over Core's 400,000.
    inputs = [
        UTXO(txid=f"{i:064x}", vout=0, value_sats=10_000, input_vbytes=68.0)
        for i in range(1_500)
    ]

    assert build_transaction(inputs, 1_000_000, 1_000, _MIN_VIABLE_CHANGE) is None


@dataclass
class _RecordingSelector:
    """Spends the largest UTXO after drawing `draws` random numbers."""

    draws: int
    name: str = "recording"
    change_targets: list[int] = field(default_factory=list)

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None:
        self.change_targets.append(params.min_change_target)
        for _ in range(self.draws):
            rng.random()
        return Choice(inputs=(max(utxos, key=lambda u: u.value_sats),))


def test_every_algorithm_gets_the_same_change_targets() -> None:
    scenario = generate_scenario(SCENARIOS[0], load_feerates(), events=80, seed=5)
    frugal, hungry = _RecordingSelector(draws=0), _RecordingSelector(draws=7)

    simulate(scenario, frugal)
    simulate(scenario, hungry)

    assert len(frugal.change_targets) == scenario.payments
    assert frugal.change_targets == hungry.change_targets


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


def test_the_waste_milp_finds_the_changeless_match_too() -> None:
    feerate = 20_000
    steps = (
        Step(StepKind.DEPOSIT, 500_000, feerate),
        Step(StepKind.DEPOSIT, 201_360, feerate),
        Step(StepKind.PAYMENT, 199_160, feerate),
    )
    scenario = Scenario(spec=SCENARIOS[0], seed=1, steps=steps)
    by_name = {s.name: s for s in selectors(milp_time_limit_seconds=10)}

    waste = simulate(scenario, by_name["MILP, waste (bitcoin-utxo-lp)"])

    assert waste.changeless == 1
    assert waste.proven_optimal == 1
    assert [u.value_sats for u in waste.final_utxos] == [500_000]


def test_the_waste_milps_changeless_decision_is_kept() -> None:
    # 100 inputs of 1,000 sats at 1.001 sat/vB. With Core's per-input fees
    # (69 each) the excess is 100,000 - 6,900 - 92,821 - 43 = 236, the cost
    # of change (32 + 204): changeless. From the transaction's own fee (6,880)
    # 299 sats of change would be left, above the minimum viable 294.
    utxos = [UTXO(f"{i:064x}", 0, 1_000, 68) for i in range(100)]
    params = CoinSelectionParams(effective_feerate=1001, min_change_target=0)

    choice = WasteMILPSelector(time_limit_seconds=10).select(
        utxos, 92_821, params, random.Random(1)
    )

    assert choice is not None
    assert choice.has_change is False
    assert len(choice.inputs) == 100
    built = build_transaction(choice.inputs, 92_821, 1001, params.min_viable_change)
    assert built is not None and built.change_sats == 299
    kept = transaction_for(choice, 92_821, 1001, params.min_viable_change)
    assert kept is not None
    assert kept.change_sats == 0
    assert kept.fee_sats == 100_000 - 92_821


def test_report_prints_a_row_per_algorithm(capsys: pytest.CaptureFixture[str]) -> None:
    main(["--events", "40", "--scenario", "payouts"])

    out = capsys.readouterr().out
    rows = [line for line in out.splitlines() if line.startswith("| ")]
    assert len(rows) == 1 + len(selectors(10))
