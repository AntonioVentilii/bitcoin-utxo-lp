"""
The exhaustive searches of src/wallet/coinselection.cpp: Branch and Bound
and CoinGrinder. Part of the MIT port (see __init__.py).
"""

from __future__ import annotations

from typing import Sequence

from simulation.coinselection.groups import (
    MAX_MONEY,
    TOTAL_TRIES,
    CoreSelection,
    OutputGroup,
    SelectionAlgorithm,
    descending,
    descending_effval_weight,
)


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
    pool = sorted(utxo_pool, key=descending)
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
    pool = sorted(utxo_pool, key=descending_effval_weight)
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
