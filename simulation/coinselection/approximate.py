"""
The other algorithms of src/wallet/coinselection.cpp, Single Random Draw
and Knapsack, and largest-first, which is not Core's. Part of the MIT port
(see __init__.py).
"""

from __future__ import annotations

import heapq
import random
from typing import Sequence

from simulation.coinselection.groups import (
    CHANGE_LOWER,
    CoreSelection,
    OutputGroup,
    SelectionAlgorithm,
    descending,
    descending_effval_weight,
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

    applicable_groups.sort(key=descending)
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
    for group in sorted(utxo_pool, key=descending_effval_weight):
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
