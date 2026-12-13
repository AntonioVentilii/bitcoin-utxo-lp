"""
BnB and CoinGrinder against every subset of small random pools: BnB's
selection has the least waste of the subsets in its range, CoinGrinder's the
least weight of the subsets that fund the target and the change.
"""

from __future__ import annotations

import itertools
import random

from simulation.coinselection.groups import (
    CoreSelection,
    OutputGroup,
    SelectionAlgorithm,
    waste,
)
from simulation.coinselection.search import coin_grinder, select_coins_bnb
from tests.test_simulation_coinselection import _NO_WEIGHT_LIMIT, _group


def _subsets(pool: list[OutputGroup]) -> list[tuple[OutputGroup, ...]]:
    return [
        combo
        for size in range(1, len(pool) + 1)
        for combo in itertools.combinations(pool, size)
    ]


def _random_pool(rng: random.Random, fee: int, long_term_fee: int) -> list[OutputGroup]:
    return [
        _group(
            rng.randrange(1_000, 50_000, 500),
            fee=fee,
            long_term_fee=long_term_fee,
            input_bytes=rng.choice((58, 68, 91)),
        )
        for _ in range(8)
    ]


def test_bnb_matches_the_least_waste_of_every_subset() -> None:
    rng = random.Random(7)
    for case in range(150):
        fee, long_term_fee = (300, 100) if case % 2 else (100, 300)
        pool = _random_pool(rng, fee, long_term_fee)
        target = rng.randrange(5_000, 100_000)
        cost_of_change = 800

        in_range = [
            s
            for s in _subsets(pool)
            if target <= sum(g.effective_value for g in s) <= target + cost_of_change
        ]
        selection = select_coins_bnb(pool, target, cost_of_change, _NO_WEIGHT_LIMIT)

        if not in_range:
            assert selection is None
            continue
        assert selection is not None
        best = min(
            waste(
                CoreSelection(s, target, SelectionAlgorithm.BNB),
                cost_of_change,
                cost_of_change,
                0,
            )
            for s in in_range
        )
        assert waste(selection, cost_of_change, cost_of_change, 0) == best


def test_coin_grinder_matches_the_least_weight_of_every_subset() -> None:
    rng = random.Random(11)
    for _ in range(150):
        pool = _random_pool(rng, 0, 0)
        target = rng.randrange(5_000, 150_000)
        change_target = rng.randrange(0, 20_000)

        funded = [
            s
            for s in _subsets(pool)
            if sum(g.effective_value for g in s) >= target + change_target
        ]
        selection = coin_grinder(pool, target, change_target, _NO_WEIGHT_LIMIT)

        if not funded:
            assert selection is None
            continue
        assert selection is not None
        assert selection.completed
        assert selection.weight == min(sum(g.weight for g in s) for s in funded)
