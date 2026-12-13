"""
The ported Bitcoin Core algorithms on cases small enough to solve by hand.
Effective values are the coin's value minus its fee, so cases with fee 0 read
as plain values.
"""

from __future__ import annotations

import itertools
import random

from bitcoin_utxo_lp import UTXO
from simulation.coinselection.approximate import (
    knapsack_solver,
    largest_first,
    select_coins_srd,
)
from simulation.coinselection.groups import (
    CHANGE_LOWER,
    CoreSelection,
    OutputGroup,
    SelectionAlgorithm,
    fee_for,
    generate_change_target,
    get_change,
    waste,
)
from simulation.coinselection.search import coin_grinder, select_coins_bnb
from simulation.coinselection.spend import CoinSelectionParams, choose_selection_result

_NO_WEIGHT_LIMIT = 10**9
_ids = itertools.count()


def _group(
    value: int, fee: int = 0, long_term_fee: int = 0, input_bytes: int = 68
) -> OutputGroup:
    utxo = UTXO(
        txid=f"{next(_ids):064x}",
        vout=0,
        value_sats=value + fee,
        input_vbytes=float(input_bytes),
    )
    return OutputGroup(
        utxo=utxo, input_bytes=input_bytes, fee=fee, long_term_fee=long_term_fee
    )


def _pool_at(params: CoinSelectionParams, values: tuple[int, ...]) -> list[OutputGroup]:
    """68 vB coins worth `values`, at the parameters' fee rates."""
    return [
        OutputGroup.from_utxo(
            UTXO(txid=f"{i:064x}", vout=0, value_sats=v, input_vbytes=68.0),
            params.effective_feerate,
            params.long_term_feerate,
        )
        for i, v in enumerate(values)
    ]


def _values(selection: CoreSelection | None) -> list[int]:
    assert selection is not None
    return sorted(g.effective_value for g in selection.groups)


def test_fee_for_rounds_up_and_never_returns_zero() -> None:
    assert fee_for(1_000, 68) == 68
    assert fee_for(1_500, 31) == 47  # 46.5
    assert fee_for(1, 10) == 1  # 0.01 rounds up to the 1 sat floor
    assert fee_for(0, 10) == 0


def test_output_group_from_utxo_uses_both_fee_rates() -> None:
    utxo = UTXO(txid="a" * 64, vout=0, value_sats=10_000, input_vbytes=67.75)
    group = OutputGroup.from_utxo(utxo, effective_feerate=2_000, long_term_feerate=500)

    assert group.input_bytes == 68
    assert group.fee == 136
    assert group.long_term_fee == 34
    assert group.effective_value == 9_864
    assert group.weight == 272


def test_params_follow_create_transaction_internal() -> None:
    params = CoinSelectionParams(effective_feerate=20_000, min_change_target=0)

    assert params.change_fee == 620  # 31 vB at 20 sat/vB
    assert params.cost_of_change == 204 + 620  # spend 68 vB at 3 sat/vB, plus create
    assert params.min_viable_change == 294  # dust: 98 vB at 3 sat/vB
    assert params.selection_target(100_000) == 100_000 + 840  # 42 vB at 20 sat/vB


def test_generate_change_target_bounds() -> None:
    rng = random.Random(1)
    assert generate_change_target(25_000, 100, rng) == 100 + CHANGE_LOWER
    for _ in range(100):
        target = generate_change_target(40_000, 100, rng)
        assert 100 + CHANGE_LOWER <= target < 100 + 80_000


def test_waste_counts_excess_without_change_and_change_cost_with_it() -> None:
    coins = (_group(6_000, fee=100, long_term_fee=50), _group(5_000, 100, 50))

    changeless = CoreSelection(coins, target=10_900, algorithm=SelectionAlgorithm.BNB)
    # inputs 2 * (100 - 50), excess 11_000 - 10_900; change 100 is below 300
    assert (
        waste(changeless, min_viable_change=300, change_cost=500, change_fee=0) == 200
    )

    with_change = CoreSelection(coins, target=10_000, algorithm=SelectionAlgorithm.CG)
    # change 11_000 - 10_000 - 31 is viable, so the change cost replaces the excess
    assert get_change(with_change, 300, 31) == 969
    assert (
        waste(with_change, min_viable_change=300, change_cost=500, change_fee=31) == 600
    )


def test_bnb_finds_the_exact_match() -> None:
    pool = [_group(v) for v in (10_000, 7_000, 5_000, 4_000)]

    selection = select_coins_bnb(pool, 11_000, 500, _NO_WEIGHT_LIMIT)

    assert _values(selection) == [4_000, 7_000]


def test_bnb_returns_none_when_nothing_lands_in_range() -> None:
    pool = [_group(v) for v in (10_000, 7_000, 5_000)]

    assert select_coins_bnb(pool, 3_500, 200, _NO_WEIGHT_LIMIT) is None


def test_bnb_prefers_fewer_inputs_at_high_fee_rates() -> None:
    # Fee above the long-term fee: each input adds 50 sats of waste.
    pool = [_group(v, fee=100, long_term_fee=50) for v in (10_000, 6_000, 4_000)]

    selection = select_coins_bnb(pool, 10_000, 500, _NO_WEIGHT_LIMIT)

    assert _values(selection) == [10_000]
    assert selection is not None
    assert waste(selection, 500, 500, 0) == 50


def test_bnb_consolidates_at_low_fee_rates() -> None:
    # Fee below the long-term fee: each input saves 50 sats of waste.
    pool = [_group(v, fee=50, long_term_fee=100) for v in (10_000, 6_000, 4_000)]

    selection = select_coins_bnb(pool, 10_000, 500, _NO_WEIGHT_LIMIT)

    assert _values(selection) == [4_000, 6_000]


def test_coin_grinder_follows_the_documented_example() -> None:
    # coinselection.cpp: A=[10/2], B=[7/1], C=[5/1], D=[4/2], target 11 gives {B, C}.
    pool = [
        _group(10, input_bytes=2),
        _group(7, input_bytes=1),
        _group(5, input_bytes=1),
        _group(4, input_bytes=2),
    ]

    selection = coin_grinder(pool, 11, 0, _NO_WEIGHT_LIMIT)

    assert _values(selection) == [5, 7]
    assert selection is not None
    assert selection.completed
    assert selection.weight == 8


def test_coin_grinder_ends_cleanly_on_a_pool_of_one() -> None:
    pool = [_group(50_000)]

    assert _values(coin_grinder(pool, 40_000, 0, _NO_WEIGHT_LIMIT)) == [50_000]
    assert coin_grinder(pool, 60_000, 0, _NO_WEIGHT_LIMIT) is None


def test_coin_grinder_funds_the_change_target() -> None:
    pool = [_group(v) for v in (60_000, 30_000, 25_000)]

    # 30_000 alone covers the target; with 30_000 of change only 60_000 does.
    selection = coin_grinder(pool, 30_000, 30_000, _NO_WEIGHT_LIMIT)

    assert _values(selection) == [60_000]


def test_coin_grinder_returns_none_on_insufficient_funds() -> None:
    pool = [_group(v) for v in (10_000, 5_000)]

    assert coin_grinder(pool, 14_000, 2_000, _NO_WEIGHT_LIMIT) is None


def test_srd_covers_the_target_plus_change_lower() -> None:
    pool = [_group(100_000)]
    rng = random.Random(0)

    selection = select_coins_srd(pool, 40_000, 1_000, rng, _NO_WEIGHT_LIMIT)
    assert _values(selection) == [100_000]
    assert selection is not None
    assert selection.target == 40_000

    # 60_000 + 50_000 + 1_000 is more than the pool holds.
    assert select_coins_srd(pool, 60_000, 1_000, rng, _NO_WEIGHT_LIMIT) is None


def test_srd_drops_the_smallest_coins_over_the_weight_limit() -> None:
    pool = [_group(70_000)] + [_group(5_000) for _ in range(3)]

    for seed in range(10):
        selection = select_coins_srd(pool, 10_000, 0, random.Random(seed), 272)
        assert _values(selection) == [70_000]


def test_knapsack_returns_an_exact_coin() -> None:
    pool = [_group(v) for v in (5_000, 3_000, 8_000)]

    selection = knapsack_solver(pool, 8_000, 1_000, random.Random(0), _NO_WEIGHT_LIMIT)

    assert _values(selection) == [8_000]


def test_knapsack_takes_all_small_coins_when_they_sum_to_the_target() -> None:
    pool = [_group(v) for v in (3_000, 7_000)]

    selection = knapsack_solver(pool, 10_000, 1_000, random.Random(0), _NO_WEIGHT_LIMIT)

    assert _values(selection) == [3_000, 7_000]


def test_knapsack_falls_back_to_the_lowest_larger_coin() -> None:
    pool = [_group(v) for v in (1_000, 2_000, 50_000, 80_000)]

    selection = knapsack_solver(pool, 10_000, 5_000, random.Random(0), _NO_WEIGHT_LIMIT)

    assert _values(selection) == [50_000]


def test_knapsack_approximates_the_subset_sum() -> None:
    pool = [_group(v) for v in (6_000, 5_000, 4_000)]

    selection = knapsack_solver(
        pool, 9_000, 100_000, random.Random(0), _NO_WEIGHT_LIMIT
    )

    assert _values(selection) == [4_000, 5_000]


def test_largest_first_takes_coins_by_value() -> None:
    pool = [_group(v) for v in (1_000, 9_000, 5_000)]

    selection = largest_first(pool, 12_000, 0, _NO_WEIGHT_LIMIT)

    assert _values(selection) == [5_000, 9_000]
    assert largest_first(pool, 15_000, 1, _NO_WEIGHT_LIMIT) is None


def test_largest_first_skips_a_coin_too_heavy_to_fit() -> None:
    heavy = _group(20_000, input_bytes=200)
    pool = [heavy, _group(9_000), _group(5_000)]

    # The 20_000 coin weighs 800 WU, over the 600 limit; two 272 WU coins fit.
    selection = largest_first(pool, 12_000, 0, 600)

    assert _values(selection) == [5_000, 9_000]


def test_choose_selection_result_prefers_a_changeless_match() -> None:
    params = CoinSelectionParams(effective_feerate=20_000, min_change_target=60_000)
    pool = _pool_at(params, (500_000, 201_360, 30_000))
    # 201_360 - 1_360 (68 vB at 20 sat/vB) pays 199_160 plus 840 (42 vB) exactly.
    target = params.selection_target(199_160)

    selection = choose_selection_result(pool, target, params, random.Random(0))

    assert selection is not None
    assert selection.algorithm == SelectionAlgorithm.BNB
    assert [g.utxo.value_sats for g in selection.groups] == [201_360]
    assert get_change(selection, params.min_viable_change, params.change_fee) == 0


def test_choose_selection_result_needs_change_without_a_match() -> None:
    params = CoinSelectionParams(effective_feerate=50_000, min_change_target=60_000)
    pool = _pool_at(params, (500_000, 400_000, 30_000))
    target = params.selection_target(100_000)

    selection = choose_selection_result(pool, target, params, random.Random(0))

    assert selection is not None
    assert len(selection.groups) == 1
    assert get_change(selection, params.min_viable_change, params.change_fee) > 0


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
