"""
A wallet that replays a scenario with one coin selection algorithm.

At each payment the algorithm picks the inputs; the simulator then builds the
transaction the same way for every algorithm, with the library's fee formula
(SimpleCoinSelectionModel.evaluate_fee_and_vbytes): a change output when the
change left after paying for it is at least Core's minimum viable change,
otherwise no change and the excess goes to the miners, as Core does. An
algorithm that decides on the change output itself (the waste MILP) keeps its
decision; the fee formula is the same.
"""

from __future__ import annotations

import dataclasses
import random
import time
from dataclasses import dataclass

from bitcoin_utxo_lp import UTXO
from simulation.coinselection.groups import (
    DEFAULT_CONSOLIDATE_FEERATE,
    P2WPKH_INPUT_VBYTES,
    fee_for,
    generate_change_target,
)
from simulation.coinselection.spend import CoinSelectionParams
from simulation.scenarios import Scenario, StepKind
from simulation.selectors import Selector
from simulation.transactions import transaction_for


@dataclass(frozen=True, slots=True)
class PaymentRecord:
    step: int
    feerate: int
    fee_sats: int
    inputs: int
    change_sats: int
    seconds: float
    is_optimal: bool | None


@dataclass(frozen=True, slots=True)
class SimulationResult:
    selector: str
    scenario: str
    payments: tuple[PaymentRecord, ...]
    failures: int
    final_utxos: tuple[UTXO, ...]

    @property
    def total_fees(self) -> int:
        return sum(p.fee_sats for p in self.payments)

    @property
    def mean_fee(self) -> float:
        return self.total_fees / len(self.payments) if self.payments else 0.0

    @property
    def mean_inputs(self) -> float:
        return (
            sum(p.inputs for p in self.payments) / len(self.payments)
            if self.payments
            else 0.0
        )

    @property
    def changeless(self) -> int:
        return sum(1 for p in self.payments if p.change_sats == 0)

    @property
    def leftover_cost(self) -> int:
        """What spending the final UTXOs costs at the long-term fee rate."""
        input_fee = fee_for(DEFAULT_CONSOLIDATE_FEERATE, P2WPKH_INPUT_VBYTES)
        return input_fee * len(self.final_utxos)

    @property
    def seconds(self) -> float:
        return sum(p.seconds for p in self.payments)

    @property
    def proven_optimal(self) -> int:
        return sum(1 for p in self.payments if p.is_optimal)

    @property
    def can_prove(self) -> bool:
        return any(p.is_optimal is not None for p in self.payments)


def _payment_params(
    payment_sats: int, feerate: int, rng: random.Random
) -> CoinSelectionParams:
    base = CoinSelectionParams(effective_feerate=feerate, min_change_target=0)
    return dataclasses.replace(
        base,
        min_change_target=generate_change_target(payment_sats, base.change_fee, rng),
    )


def simulate(scenario: Scenario, selector: Selector) -> SimulationResult:
    # Two streams, so every algorithm gets the same change targets however
    # many random numbers it draws itself.
    params_rng = random.Random(scenario.seed)
    selection_rng = random.Random(f"selection-{scenario.seed}")
    utxos: list[UTXO] = []
    records: list[PaymentRecord] = []
    failures = 0
    for index, step in enumerate(scenario.steps):
        txid = f"{index:064x}"
        if step.kind == StepKind.DEPOSIT:
            utxos.append(UTXO(txid, 0, step.amount_sats, P2WPKH_INPUT_VBYTES))
            continue

        params = _payment_params(step.amount_sats, step.feerate, params_rng)
        start = time.perf_counter()
        choice = (
            selector.select(utxos, step.amount_sats, params, selection_rng)
            if utxos
            else None
        )
        seconds = time.perf_counter() - start
        tx = (
            None
            if choice is None
            else transaction_for(
                choice, step.amount_sats, step.feerate, params.min_viable_change
            )
        )
        if choice is None or tx is None:
            failures += 1
            continue

        spent = set(tx.inputs)
        utxos = [u for u in utxos if u not in spent]
        if tx.change_sats:
            utxos.append(UTXO(txid, 1, tx.change_sats, P2WPKH_INPUT_VBYTES))
        records.append(
            PaymentRecord(
                step=index,
                feerate=step.feerate,
                fee_sats=tx.fee_sats,
                inputs=len(tx.inputs),
                change_sats=tx.change_sats,
                seconds=seconds,
                is_optimal=choice.is_optimal,
            )
        )
    return SimulationResult(
        selector=selector.name,
        scenario=scenario.spec.name,
        payments=tuple(records),
        failures=failures,
        final_utxos=tuple(utxos),
    )
