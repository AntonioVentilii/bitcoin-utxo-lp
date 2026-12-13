from __future__ import annotations

from simulation.coinselection.groups import DEFAULT_MIN_RELAY_TX_FEE
from simulation.feerates import FeeRatePoint, load_feerates
from simulation.scenarios import SCENARIOS, StepKind, generate_scenario


def test_a_seed_reproduces_its_scenario() -> None:
    feerates = load_feerates()
    spec = SCENARIOS[0]

    first = generate_scenario(spec, feerates, events=300, seed=3)

    assert generate_scenario(spec, feerates, events=300, seed=3) == first
    assert generate_scenario(spec, feerates, events=300, seed=4) != first


def test_every_payment_is_covered_by_earlier_deposits() -> None:
    feerates = load_feerates()
    for spec in SCENARIOS:
        scenario = generate_scenario(spec, feerates, events=500, seed=1)

        assert len(scenario.steps) == 500
        assert all(
            s.kind == StepKind.DEPOSIT for s in scenario.steps[: spec.initial_deposits]
        )
        balance = 0
        for step in scenario.steps:
            if step.kind == StepKind.DEPOSIT:
                balance += step.amount_sats
            else:
                assert step.amount_sats <= balance // 2
                balance -= step.amount_sats


def test_fee_rates_follow_the_history_with_the_relay_floor() -> None:
    feerates = [
        FeeRatePoint(timestamp=t, avg_height=t, p10=0, p50=median, p90=median)
        for t, median in enumerate((0, 5, 40, 2))
    ]

    scenario = generate_scenario(SCENARIOS[0], feerates, events=8, seed=1)

    assert [s.feerate for s in scenario.steps] == [
        DEFAULT_MIN_RELAY_TX_FEE,
        DEFAULT_MIN_RELAY_TX_FEE,
        5_000,
        5_000,
        40_000,
        40_000,
        2_000,
        2_000,
    ]
