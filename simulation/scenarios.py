"""
Synthetic payment scenarios: deposits and payments drawn with a fixed seed,
spread evenly over the historical fee rates.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from enum import StrEnum
from typing import Sequence

from simulation.coinselection.groups import DEFAULT_MIN_RELAY_TX_FEE
from simulation.feerates import FeeRatePoint

# Spread of the log-normal amounts: about two thirds of them fall between
# median / e and median * e.
_AMOUNT_SIGMA = 1.0
_MIN_AMOUNT_SATS = 5_000


class StepKind(StrEnum):
    DEPOSIT = "deposit"
    PAYMENT = "payment"


@dataclass(frozen=True, slots=True)
class Step:
    """One event of a scenario, at the fee rate (sat/kvB) of its time."""

    kind: StepKind
    amount_sats: int
    feerate: int


@dataclass(frozen=True, slots=True)
class ScenarioSpec:
    name: str
    description: str
    deposit_share: float
    deposit_median_sats: int
    payment_median_sats: int
    # Deposits that open the scenario, so the first payments can be funded.
    initial_deposits: int


@dataclass(frozen=True, slots=True)
class Scenario:
    spec: ScenarioSpec
    seed: int
    steps: tuple[Step, ...]

    @property
    def payments(self) -> int:
        return sum(1 for s in self.steps if s.kind == StepKind.PAYMENT)


SCENARIOS = (
    ScenarioSpec(
        name="balanced",
        description="as many deposits as payments, of similar size",
        deposit_share=0.5,
        deposit_median_sats=1_000_000,
        payment_median_sats=1_000_000,
        initial_deposits=5,
    ),
    ScenarioSpec(
        name="merchant",
        description="many small deposits, fewer larger payments",
        deposit_share=0.75,
        deposit_median_sats=300_000,
        payment_median_sats=800_000,
        initial_deposits=10,
    ),
    ScenarioSpec(
        name="payouts",
        description="few large deposits, many small payments",
        deposit_share=0.1,
        deposit_median_sats=10_000_000,
        payment_median_sats=500_000,
        initial_deposits=3,
    ),
)


def _amount(rng: random.Random, median_sats: int) -> int:
    drawn = rng.lognormvariate(math.log(median_sats), _AMOUNT_SIGMA)
    return max(_MIN_AMOUNT_SATS, round(drawn))


def generate_scenario(
    spec: ScenarioSpec,
    feerates: Sequence[FeeRatePoint],
    events: int,
    seed: int,
) -> Scenario:
    """
    `events` steps, the kth at the median fee rate of point k * len / events.
    A payment larger than half the deposits not yet paid out becomes a
    deposit. That keeps most payments fundable, but the generator does not
    know the fees an algorithm will have paid, so a payment can still fail;
    the simulator counts it as that algorithm's failure.
    """
    rng = random.Random(seed)
    steps: list[Step] = []
    balance = 0
    for k in range(events):
        point = feerates[k * len(feerates) // events]
        # Core v29 never pays less than its minimum relay fee; the API rounds
        # sub-sat medians down to 0.
        feerate = max(point.p50 * 1000, DEFAULT_MIN_RELAY_TX_FEE)

        is_deposit = k < spec.initial_deposits or rng.random() < spec.deposit_share
        if not is_deposit:
            amount = _amount(rng, spec.payment_median_sats)
            if amount <= balance // 2:
                steps.append(Step(StepKind.PAYMENT, amount, feerate))
                balance -= amount
                continue
        amount = _amount(rng, spec.deposit_median_sats)
        steps.append(Step(StepKind.DEPOSIT, amount, feerate))
        balance += amount
    return Scenario(spec=spec, seed=seed, steps=tuple(steps))
