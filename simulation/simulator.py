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
from typing import Callable, Protocol, Sequence

from bitcoin_utxo_lp import (
    UTXO,
    SelectionParams,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
    TxSizing,
    WasteCoinSelectionModel,
    WasteMILPSolver,
)
from simulation.coinselection import (
    DEFAULT_CONSOLIDATE_FEERATE,
    MAX_STANDARD_TX_WEIGHT,
    P2WPKH_INPUT_VBYTES,
    P2WPKH_OUTPUT_VBYTES,
    WITNESS_SCALE_FACTOR,
    CoinSelectionParams,
    CoreSelection,
    OutputGroup,
    choose_selection_result,
    coin_grinder,
    fee_for,
    generate_change_target,
    knapsack_solver,
    largest_first,
    positive_groups,
    select_coins_srd,
)
from simulation.scenarios import Scenario, StepKind

# Version, locktime, the two counts and the segwit marker and flag (2 WU).
P2WPKH_TX_OVERHEAD_VBYTES = 10.5
WITH_CHANGE = TxSizing(
    base_overhead_vbytes=P2WPKH_TX_OVERHEAD_VBYTES,
    recipient_output_vbytes=P2WPKH_OUTPUT_VBYTES,
    change_output_vbytes=P2WPKH_OUTPUT_VBYTES,
)
CHANGELESS = dataclasses.replace(WITH_CHANGE, change_output_vbytes=0.0)


@dataclass(frozen=True, slots=True)
class Choice:
    """
    The inputs an algorithm picked; is_optimal when it can prove them best.
    has_change is the change output the algorithm decided on, or None when it
    leaves that to the simulator, as Core's algorithms leave it to GetChange.
    """

    inputs: tuple[UTXO, ...]
    is_optimal: bool | None = None
    has_change: bool | None = None


class Selector(Protocol):
    @property
    def name(self) -> str: ...

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None: ...


_CoreRun = Callable[
    [list[OutputGroup], int, CoinSelectionParams, random.Random],
    CoreSelection | None,
]


def _core_wallet(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    return choose_selection_result(groups, target, params, rng)


def _coin_grinder(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    return coin_grinder(
        positive_groups(groups),
        target,
        params.min_change_target,
        params.max_selection_weight,
    )


def _srd(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    return select_coins_srd(
        positive_groups(groups),
        target,
        params.change_fee,
        rng,
        params.max_selection_weight,
    )


def _knapsack(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    return knapsack_solver(
        groups, target, params.min_change_target, rng, params.max_selection_weight
    )


def _largest_first(
    groups: list[OutputGroup],
    target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    # A naive wallet funds the change output and the smallest change it keeps.
    return largest_first(
        groups,
        target,
        params.change_fee + params.min_viable_change,
        params.max_selection_weight,
    )


@dataclass(frozen=True, slots=True)
class CoreSelector:
    """One of the ported algorithms, given Core's parameters for the payment."""

    name: str
    run: _CoreRun

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None:
        groups = [
            OutputGroup.from_utxo(u, params.effective_feerate, params.long_term_feerate)
            for u in utxos
        ]
        selection = self.run(groups, params.selection_target(payment_sats), params, rng)
        if selection is None:
            return None
        return Choice(inputs=tuple(g.utxo for g in selection.groups))


def _milp_params(payment_sats: int, params: CoinSelectionParams) -> SelectionParams:
    """The library's parameters for a payment, keeping Core's minimum viable change."""
    return SelectionParams(
        target_sats=payment_sats,
        fee_rate_sat_per_vb=params.effective_feerate / 1000,
        min_change_sats=params.min_viable_change,
        sizing=WITH_CHANGE,
    )


@dataclass(frozen=True, slots=True)
class MILPSelector:
    """The library's fee-minimising model, through its public API."""

    time_limit_seconds: int
    name: str = "MILP (bitcoin-utxo-lp)"

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None:
        model = SimpleCoinSelectionModel(
            utxos=list(utxos), params=_milp_params(payment_sats, params)
        )
        try:
            result = SimpleMILPSolver(self.time_limit_seconds).solve(model)
        except RuntimeError:
            return None
        return Choice(inputs=result.selected, is_optimal=result.is_optimal)


@dataclass(frozen=True, slots=True)
class WasteMILPSelector:
    """
    The library's waste-minimising model, through its public API, with Core's
    long-term and discard fee rates and change spend size for the payment.
    """

    time_limit_seconds: int
    name: str = "MILP, waste (bitcoin-utxo-lp)"

    def select(
        self,
        utxos: Sequence[UTXO],
        payment_sats: int,
        params: CoinSelectionParams,
        rng: random.Random,
    ) -> Choice | None:
        model = WasteCoinSelectionModel(
            utxos=list(utxos),
            params=_milp_params(payment_sats, params),
            change_spend_vbytes=params.change_spend_size,
            long_term_fee_rate_sat_per_vb=params.long_term_feerate / 1000,
            discard_fee_rate_sat_per_vb=params.discard_feerate / 1000,
        )
        try:
            result = WasteMILPSolver(self.time_limit_seconds).solve(model)
        except RuntimeError:
            return None
        # The model decides on the change output with Core's per-input fees;
        # at fractional fee rates that can differ from what the simulator
        # would decide from the transaction's fee, so its choice is kept.
        return Choice(
            inputs=result.selected,
            is_optimal=result.is_optimal,
            has_change=result.change_sats > 0,
        )


def selectors(milp_time_limit_seconds: int) -> tuple[Selector, ...]:
    """Every algorithm the report compares."""
    return (
        CoreSelector("Core wallet (waste choice)", _core_wallet),
        CoreSelector("CoinGrinder", _coin_grinder),
        CoreSelector("Knapsack", _knapsack),
        CoreSelector("SRD", _srd),
        CoreSelector("Largest first", _largest_first),
        MILPSelector(milp_time_limit_seconds),
        WasteMILPSelector(milp_time_limit_seconds),
    )


@dataclass(frozen=True, slots=True)
class Transaction:
    inputs: tuple[UTXO, ...]
    fee_sats: int
    # 0 when the transaction has no change output.
    change_sats: int


def _standard_fee(
    inputs: Sequence[UTXO], payment_sats: int, feerate: int, sizing: TxSizing
) -> int | None:
    """The fee, or None when the transaction is over Core's standard weight."""
    model = SimpleCoinSelectionModel(
        utxos=list(inputs),
        params=SelectionParams(
            target_sats=payment_sats,
            fee_rate_sat_per_vb=feerate / 1000,
            min_change_sats=0,
            sizing=sizing,
        ),
    )
    fee, vbytes = model.evaluate_fee_and_vbytes(inputs)
    if vbytes * WITNESS_SCALE_FACTOR > MAX_STANDARD_TX_WEIGHT:
        return None
    return fee


def _with_change(
    inputs: Sequence[UTXO], payment_sats: int, feerate: int, min_viable_change: int
) -> Transaction | None:
    total = sum(u.value_sats for u in inputs)
    fee = _standard_fee(inputs, payment_sats, feerate, WITH_CHANGE)
    if fee is not None and total - payment_sats - fee >= min_viable_change:
        return Transaction(tuple(inputs), fee, total - payment_sats - fee)
    return None


def _changeless(
    inputs: Sequence[UTXO], payment_sats: int, feerate: int
) -> Transaction | None:
    total = sum(u.value_sats for u in inputs)
    fee = _standard_fee(inputs, payment_sats, feerate, CHANGELESS)
    if fee is not None and total - payment_sats >= fee:
        return Transaction(tuple(inputs), total - payment_sats, 0)
    return None


def build_transaction(
    inputs: Sequence[UTXO], payment_sats: int, feerate: int, min_viable_change: int
) -> Transaction | None:
    """
    The payment funded by `inputs`, or None when they cannot pay its fee or
    would make a transaction over Core's standard weight.
    """
    return _with_change(
        inputs, payment_sats, feerate, min_viable_change
    ) or _changeless(inputs, payment_sats, feerate)


def transaction_for(
    choice: Choice, payment_sats: int, feerate: int, min_viable_change: int
) -> Transaction | None:
    """The transaction of a choice: its own change decision, if it made one."""
    if choice.has_change is None:
        return build_transaction(
            choice.inputs, payment_sats, feerate, min_viable_change
        )
    if choice.has_change:
        return _with_change(choice.inputs, payment_sats, feerate, min_viable_change)
    return _changeless(choice.inputs, payment_sats, feerate)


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
