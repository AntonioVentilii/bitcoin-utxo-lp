"""
Bitcoin Core's coin selection algorithms, ported to Python for the simulator.

Followed: Bitcoin Core v29.0, src/wallet/coinselection.cpp and the parts of
src/wallet/spend.cpp that set the parameters and choose between results
(https://github.com/bitcoin/bitcoin/tree/v29.0/src/wallet). Bitcoin Core is
Copyright (c) 2009-2025 The Bitcoin Core developers and Copyright (c) 2009-2025
Bitcoin Developers, under the MIT licence in simulation/COPYING-bitcoin-core,
which this port keeps. Each function names the C++ function it follows and
keeps its control flow, so the two can be read side by side.

Units are Core's: amounts in sats, sizes in vbytes, weights in weight units and
fee rates in sat/kvB, as in CFeeRate.

Where this differs from Core, on purpose:
  - every output group holds one UTXO (no -avoidpartialspends grouping);
  - randomness comes from a seeded random.Random instead of FastRandomContext,
    so a run can be replayed;
  - every coin is confirmed, so there are no ancestor bump fees;
  - fees are never subtracted from the recipient's amount.
"""

from __future__ import annotations

import heapq
import math
import random
from dataclasses import dataclass
from enum import StrEnum
from typing import Sequence

from bitcoin_utxo_lp import UTXO

# coinselection.cpp: the attempts BnB and CoinGrinder make before giving up.
TOTAL_TRIES = 100_000
# coinselection.h: bounds of the random change target.
CHANGE_LOWER = 50_000
CHANGE_UPPER = 1_000_000
WITNESS_SCALE_FACTOR = 4
# policy.h
MAX_STANDARD_TX_WEIGHT = 400_000
DUST_RELAY_TX_FEE = 3_000
# The lowest fee rate the wallet pays.
DEFAULT_MIN_RELAY_TX_FEE = 1_000
# consensus/amount.h
MAX_MONEY = 21_000_000 * 100_000_000
# wallet.h: the long-term fee rate estimate (-consolidatefeerate).
DEFAULT_CONSOLIDATE_FEERATE = 10_000

# Sizes of a P2WPKH wallet, in vbytes, as Core estimates them for a maximum
# size signature.
P2WPKH_INPUT_VBYTES = 68
P2WPKH_OUTPUT_VBYTES = 31
# policy.cpp GetDustThreshold: the output plus the 67 vbytes that spend a
# witness output.
P2WPKH_DUST_VBYTES = P2WPKH_OUTPUT_VBYTES + 67
# spend.cpp: version, locktime and the input count, plus the output count.
TX_HEADER_VBYTES = 10 + 1


class SelectionAlgorithm(StrEnum):
    """Names as GetAlgorithmName gives them; LARGEST_FIRST is not Core's."""

    BNB = "bnb"
    KNAPSACK = "knapsack"
    SRD = "srd"
    CG = "cg"
    LARGEST_FIRST = "largest_first"


def fee_for(feerate: int, vbytes: int) -> int:
    """
    CFeeRate::GetFee: the fee for a size, rounded up, at least 1 sat. Since
    v27 Core rounds up (std::ceil); older versions truncated.
    """
    fee = -(-feerate * vbytes // 1000)
    if fee == 0 and vbytes != 0 and feerate > 0:
        return 1
    return fee


@dataclass(frozen=True, slots=True)
class OutputGroup:
    """OutputGroup holding a single coin."""

    utxo: UTXO
    input_bytes: int
    fee: int
    long_term_fee: int

    @classmethod
    def from_utxo(
        cls, utxo: UTXO, effective_feerate: int, long_term_feerate: int
    ) -> OutputGroup:
        input_bytes = math.ceil(utxo.input_vbytes)
        return cls(
            utxo=utxo,
            input_bytes=input_bytes,
            fee=fee_for(effective_feerate, input_bytes),
            long_term_fee=fee_for(long_term_feerate, input_bytes),
        )

    @property
    def effective_value(self) -> int:
        return self.utxo.value_sats - self.fee

    @property
    def weight(self) -> int:
        return self.input_bytes * WITNESS_SCALE_FACTOR


@dataclass(frozen=True, slots=True)
class CoreSelection:
    """SelectionResult: the groups an algorithm picked for a selection target."""

    groups: tuple[OutputGroup, ...]
    target: int
    algorithm: SelectionAlgorithm
    # False when CoinGrinder stopped at TOTAL_TRIES before exhausting the search.
    completed: bool = True

    @property
    def selected_value(self) -> int:
        return sum(g.utxo.value_sats for g in self.groups)

    @property
    def selected_effective_value(self) -> int:
        return sum(g.effective_value for g in self.groups)

    @property
    def weight(self) -> int:
        return sum(g.weight for g in self.groups)


@dataclass(frozen=True, slots=True)
class CoinSelectionParams:
    """
    CoinSelectionParams as CreateTransactionInternal fills it for a P2WPKH
    wallet paying one recipient. Fee rates are in sat/kvB.
    """

    effective_feerate: int
    min_change_target: int
    long_term_feerate: int = DEFAULT_CONSOLIDATE_FEERATE
    # GetDiscardRate: the 1008-block estimate capped at 10 sat/vB, floored at
    # the dust relay fee. The simulator has no estimator and takes the floor.
    discard_feerate: int = DUST_RELAY_TX_FEE
    change_output_size: int = P2WPKH_OUTPUT_VBYTES
    change_spend_size: int = P2WPKH_INPUT_VBYTES
    tx_noinputs_size: int = TX_HEADER_VBYTES + P2WPKH_OUTPUT_VBYTES
    max_tx_weight: int = MAX_STANDARD_TX_WEIGHT

    @property
    def change_fee(self) -> int:
        return fee_for(self.effective_feerate, self.change_output_size)

    @property
    def cost_of_change(self) -> int:
        return fee_for(self.discard_feerate, self.change_spend_size) + self.change_fee

    @property
    def min_viable_change(self) -> int:
        change_spend_fee = fee_for(self.discard_feerate, self.change_spend_size)
        dust = fee_for(self.discard_feerate, P2WPKH_DUST_VBYTES)
        return max(change_spend_fee + 1, dust)

    @property
    def max_changeless_selection_weight(self) -> int:
        """The weight left for inputs in a transaction without change."""
        return self.max_tx_weight - self.tx_noinputs_size * WITNESS_SCALE_FACTOR

    @property
    def max_selection_weight(self) -> int:
        """The weight left for inputs once a change output is added."""
        return (
            self.max_changeless_selection_weight
            - self.change_output_size * WITNESS_SCALE_FACTOR
        )

    def selection_target(self, recipients_sum: int) -> int:
        """The payment plus the fee for everything but the inputs and change."""
        return recipients_sum + fee_for(self.effective_feerate, self.tx_noinputs_size)


def generate_change_target(
    payment_value: int, change_fee: int, rng: random.Random
) -> int:
    """GenerateChangeTarget: a random change budget for Knapsack and CoinGrinder."""
    if payment_value <= CHANGE_LOWER // 2:
        return change_fee + CHANGE_LOWER
    upper_bound = min(payment_value * 2, CHANGE_UPPER)
    return change_fee + rng.randrange(upper_bound - CHANGE_LOWER) + CHANGE_LOWER


def get_change(
    selection: CoreSelection, min_viable_change: int, change_fee: int
) -> int:
    """SelectionResult::GetChange: the change to create, 0 when below viable."""
    change = selection.selected_effective_value - selection.target - change_fee
    return 0 if change < min_viable_change else change


def waste(
    selection: CoreSelection,
    min_viable_change: int,
    change_cost: int,
    change_fee: int,
) -> int:
    """
    SelectionResult::RecalculateWaste: the cost of spending the inputs now
    rather than at the long-term fee rate, plus the cost of the change output
    or, without one, the excess given to the miners.
    """
    total = sum(g.fee - g.long_term_fee for g in selection.groups)
    if get_change(selection, min_viable_change, change_fee):
        return total + change_cost
    return total + selection.selected_effective_value - selection.target


def positive_groups(groups: Sequence[OutputGroup]) -> list[OutputGroup]:
    """The positive_group of GroupOutputs: coins worth more than their fee."""
    return [g for g in groups if g.effective_value > 0]


def _descending(group: OutputGroup) -> tuple[int, int]:
    # coinselection.cpp `descending`: lower waste first on tied values.
    return (-group.effective_value, group.fee - group.long_term_fee)


def _descending_effval_weight(group: OutputGroup) -> tuple[int, int]:
    return (-group.effective_value, group.weight)


def select_coins_bnb(
    utxo_pool: Sequence[OutputGroup],
    selection_target: int,
    cost_of_change: int,
    max_selection_weight: int,
) -> CoreSelection | None:
    """
    SelectCoinsBnB: the changeless input set whose value lands in
    [target, target + cost_of_change] with the least waste.
    """
    if sum(g.effective_value for g in utxo_pool) < selection_target or not utxo_pool:
        return None
    pool = sorted(utxo_pool, key=_descending)
    curr_available_value = sum(g.effective_value for g in pool)

    curr_value = 0
    curr_selection: list[int] = []
    curr_selection_weight = 0
    curr_waste = 0
    best_selection: list[int] = []
    best_waste = MAX_MONEY
    is_feerate_high = pool[0].fee > pool[0].long_term_fee

    curr_try = 0
    utxo_pool_index = 0
    while curr_try < TOTAL_TRIES:
        backtrack = False
        if (
            curr_value + curr_available_value < selection_target
            or curr_value > selection_target + cost_of_change
            or (curr_waste > best_waste and is_feerate_high)
        ):
            backtrack = True
        elif curr_selection_weight > max_selection_weight:
            backtrack = True
        elif curr_value >= selection_target:
            curr_waste += curr_value - selection_target
            if curr_waste <= best_waste:
                best_selection = list(curr_selection)
                best_waste = curr_waste
            curr_waste -= curr_value - selection_target
            backtrack = True

        if backtrack:
            if not curr_selection:
                break
            utxo_pool_index -= 1
            while utxo_pool_index > curr_selection[-1]:
                curr_available_value += pool[utxo_pool_index].effective_value
                utxo_pool_index -= 1
            utxo = pool[utxo_pool_index]
            curr_value -= utxo.effective_value
            curr_waste -= utxo.fee - utxo.long_term_fee
            curr_selection_weight -= utxo.weight
            curr_selection.pop()
        else:
            utxo = pool[utxo_pool_index]
            curr_available_value -= utxo.effective_value
            previous = pool[utxo_pool_index - 1]
            # Skip the inclusion branch of a clone of an omitted predecessor.
            if (
                not curr_selection
                or utxo_pool_index - 1 == curr_selection[-1]
                or utxo.effective_value != previous.effective_value
                or utxo.fee != previous.fee
            ):
                curr_selection.append(utxo_pool_index)
                curr_value += utxo.effective_value
                curr_waste += utxo.fee - utxo.long_term_fee
                curr_selection_weight += utxo.weight
        curr_try += 1
        utxo_pool_index += 1

    if not best_selection:
        return None
    return CoreSelection(
        groups=tuple(pool[i] for i in best_selection),
        target=selection_target,
        algorithm=SelectionAlgorithm.BNB,
    )


def coin_grinder(
    utxo_pool: Sequence[OutputGroup],
    selection_target: int,
    change_target: int,
    max_selection_weight: int,
) -> CoreSelection | None:
    """
    CoinGrinder: the lowest-weight input set that funds the target plus a
    change budget, by a depth-first search with the same SHIFT, CUT and
    EXPLORE steps as Core.
    """
    pool = sorted(utxo_pool, key=_descending_effval_weight)
    size = len(pool)
    lookahead = [0] * size
    min_tail_weight = [0] * size
    total_available = 0
    min_group_weight = 2**31 - 1
    for index in reversed(range(size)):
        lookahead[index] = total_available
        min_tail_weight[index] = min_group_weight
        total_available += pool[index].effective_value
        min_group_weight = min(min_group_weight, pool[index].weight)

    total_target = selection_target + change_target
    if total_available < total_target or not pool:
        return None

    curr_selection: list[int] = []
    best_selection: list[int] = []
    curr_amount = 0
    best_selection_amount = MAX_MONEY
    curr_weight = 0
    best_selection_weight = max_selection_weight
    next_utxo = 0

    def deselect_last() -> None:
        nonlocal curr_amount, curr_weight
        utxo = pool[curr_selection.pop()]
        curr_amount -= utxo.effective_value
        curr_weight -= utxo.weight

    completed = False
    curr_try = 0
    is_done = False
    while not is_done:
        should_shift = False
        should_cut = False
        utxo = pool[next_utxo]
        curr_amount += utxo.effective_value
        curr_weight += utxo.weight
        curr_selection.append(next_utxo)
        next_utxo += 1
        curr_try += 1

        tail = curr_selection[-1]
        tail_utxo = pool[tail]
        if curr_amount + lookahead[tail] < total_target:
            should_cut = True
        elif curr_weight > best_selection_weight:
            if tail_utxo.weight <= min_tail_weight[tail]:
                should_cut = True
            else:
                should_shift = True
        elif curr_amount >= total_target:
            should_shift = True
            if curr_weight < best_selection_weight or (
                curr_weight == best_selection_weight
                and curr_amount < best_selection_amount
            ):
                best_selection = list(curr_selection)
                best_selection_weight = curr_weight
                best_selection_amount = curr_amount
        elif best_selection and (
            curr_weight
            + min_tail_weight[tail]
            * -(-(total_target - curr_amount) // tail_utxo.effective_value)
            > best_selection_weight
        ):
            if tail_utxo.weight <= min_tail_weight[tail]:
                should_cut = True
            else:
                should_shift = True

        if curr_try >= TOTAL_TRIES:
            break

        if next_utxo == size:
            should_cut = True

        if should_cut:
            deselect_last()
            should_shift = True

        while should_shift:
            if not curr_selection:
                is_done = True
                completed = True
                break
            next_utxo = curr_selection[-1] + 1
            deselect_last()
            should_shift = False
            # A clone of the UTXO just omitted would only repeat a selection.
            while (
                pool[next_utxo - 1].effective_value == pool[next_utxo].effective_value
            ):
                if next_utxo >= size - 1:
                    should_shift = True
                    break
                next_utxo += 1

    if not best_selection:
        return None
    return CoreSelection(
        groups=tuple(pool[i] for i in best_selection),
        target=selection_target,
        algorithm=SelectionAlgorithm.CG,
        completed=completed,
    )


def select_coins_srd(
    utxo_pool: Sequence[OutputGroup],
    target_value: int,
    change_fee: int,
    rng: random.Random,
    max_selection_weight: int,
) -> CoreSelection | None:
    """
    SelectCoinsSRD: draw coins in random order until they fund the target, the
    change fee and CHANGE_LOWER; over the weight limit, drop the smallest.
    """
    # The selection's own target stays the payment target; only the draw
    # aims higher.
    draw_target = target_value + CHANGE_LOWER + change_fee
    indexes = list(range(len(utxo_pool)))
    rng.shuffle(indexes)

    heap: list[tuple[int, int]] = []
    selected_eff_value = 0
    weight = 0
    for i in indexes:
        group = utxo_pool[i]
        heapq.heappush(heap, (group.effective_value, i))
        selected_eff_value += group.effective_value
        weight += group.weight

        if weight > max_selection_weight:
            while True:
                _, smallest = heapq.heappop(heap)
                selected_eff_value -= utxo_pool[smallest].effective_value
                weight -= utxo_pool[smallest].weight
                if not heap or weight <= max_selection_weight:
                    break

        if selected_eff_value >= draw_target:
            return CoreSelection(
                groups=tuple(utxo_pool[j] for _, j in sorted(heap)),
                target=target_value,
                algorithm=SelectionAlgorithm.SRD,
            )
    return None


def _approximate_best_subset(
    rng: random.Random,
    groups: Sequence[OutputGroup],
    total_lower: int,
    target_value: int,
    max_selection_weight: int,
    iterations: int = 1000,
) -> tuple[list[bool], int]:
    """ApproximateBestSubset: random subset sums closest above the target."""
    best = [True] * len(groups)
    best_total = total_lower

    rep = 0
    while rep < iterations and best_total != target_value:
        included = [False] * len(groups)
        total = 0
        selected_weight = 0
        reached_target = False
        for n_pass in range(2):
            if reached_target:
                break
            for i, group in enumerate(groups):
                take = rng.getrandbits(1) == 1 if n_pass == 0 else not included[i]
                if not take:
                    continue
                total += group.effective_value
                selected_weight += group.weight
                included[i] = True
                if total >= target_value and selected_weight <= max_selection_weight:
                    reached_target = True
                    if total < best_total:
                        best_total = total
                        best = list(included)
                    total -= group.effective_value
                    selected_weight -= group.weight
                    included[i] = False
        rep += 1
    return best, best_total


def knapsack_solver(
    groups: Sequence[OutputGroup],
    target_value: int,
    change_target: int,
    rng: random.Random,
    max_selection_weight: int,
) -> CoreSelection | None:
    """
    KnapsackSolver: an exact match, else the closest random subset above the
    target (and change), else the smallest coin larger than both.
    """

    def result(chosen: Sequence[OutputGroup]) -> CoreSelection:
        return CoreSelection(
            groups=tuple(chosen),
            target=target_value,
            algorithm=SelectionAlgorithm.KNAPSACK,
        )

    shuffled = list(groups)
    rng.shuffle(shuffled)

    lowest_larger: OutputGroup | None = None
    applicable_groups: list[OutputGroup] = []
    total_lower = 0
    for group in shuffled:
        if group.weight > max_selection_weight:
            continue
        if group.effective_value == target_value:
            return result([group])
        if group.effective_value < target_value + change_target:
            applicable_groups.append(group)
            total_lower += group.effective_value
        elif (
            lowest_larger is None
            or group.effective_value < lowest_larger.effective_value
        ):
            lowest_larger = group

    if total_lower == target_value:
        if sum(g.weight for g in applicable_groups) <= max_selection_weight:
            return result(applicable_groups)

    if total_lower < target_value:
        return None if lowest_larger is None else result([lowest_larger])

    applicable_groups.sort(key=_descending)
    best, best_total = _approximate_best_subset(
        rng, applicable_groups, total_lower, target_value, max_selection_weight
    )
    if best_total != target_value and total_lower >= target_value + change_target:
        best, best_total = _approximate_best_subset(
            rng,
            applicable_groups,
            total_lower,
            target_value + change_target,
            max_selection_weight,
        )

    if lowest_larger is not None and (
        (best_total != target_value and best_total < target_value + change_target)
        or lowest_larger.effective_value <= best_total
    ):
        return result([lowest_larger])

    chosen = [g for g, take in zip(applicable_groups, best, strict=True) if take]
    if sum(g.weight for g in chosen) > max_selection_weight:
        return None if lowest_larger is None else result([lowest_larger])
    return result(chosen)


def largest_first(
    utxo_pool: Sequence[OutputGroup],
    selection_target: int,
    change_target: int,
    max_selection_weight: int,
) -> CoreSelection | None:
    """
    Not Core's: the naive reference. Takes the coins with the largest effective
    value until they fund the target and the change budget.
    """
    chosen: list[OutputGroup] = []
    amount = 0
    weight = 0
    for group in sorted(utxo_pool, key=_descending_effval_weight):
        if group.effective_value <= 0:
            break
        # A heavy coin may not fit where a lighter, smaller one still does.
        if weight + group.weight > max_selection_weight:
            continue
        chosen.append(group)
        amount += group.effective_value
        weight += group.weight
        if amount >= selection_target + change_target:
            return CoreSelection(
                groups=tuple(chosen),
                target=selection_target,
                algorithm=SelectionAlgorithm.LARGEST_FIRST,
            )
    return None


def _less_waste(
    a: CoreSelection, b: CoreSelection, params: CoinSelectionParams
) -> bool:
    """SelectionResult::operator<: less waste, then more inputs."""
    waste_a = waste(
        a, params.min_viable_change, params.cost_of_change, params.change_fee
    )
    waste_b = waste(
        b, params.min_viable_change, params.cost_of_change, params.change_fee
    )
    return waste_a < waste_b or (waste_a == waste_b and len(a.groups) > len(b.groups))


def choose_selection_result(
    groups: Sequence[OutputGroup],
    selection_target: int,
    params: CoinSelectionParams,
    rng: random.Random,
) -> CoreSelection | None:
    """
    ChooseSelectionResult: run BnB, Knapsack, CoinGrinder (from three times
    the long-term fee rate) and SRD, and keep the result with the least waste.
    """
    positive_group = positive_groups(groups)
    results: list[CoreSelection] = []

    bnb = select_coins_bnb(
        positive_group,
        selection_target,
        params.cost_of_change,
        params.max_changeless_selection_weight,
    )
    if bnb is not None:
        results.append(bnb)

    knapsack = knapsack_solver(
        groups,
        selection_target,
        params.min_change_target,
        rng,
        params.max_selection_weight,
    )
    if knapsack is not None:
        results.append(knapsack)

    if params.effective_feerate > 3 * params.long_term_feerate:
        cg = coin_grinder(
            positive_group,
            selection_target,
            params.min_change_target,
            params.max_selection_weight,
        )
        if cg is not None:
            results.append(cg)

    srd = select_coins_srd(
        positive_group,
        selection_target,
        params.change_fee,
        rng,
        params.max_selection_weight,
    )
    if srd is not None:
        results.append(srd)

    best: CoreSelection | None = None
    for candidate in results:
        if best is None or _less_waste(candidate, best, params):
            best = candidate
    return best
