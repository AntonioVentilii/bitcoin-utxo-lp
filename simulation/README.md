# Coin selection simulator

Measures how much each coin selection algorithm spends over a long run of
payments. Not part of the published package: it lives outside `src/` and only
calls the library through its public API.

A wallet's spending cannot be read off the chain, because the chain does not
show which UTXOs the wallet could have chosen from. So, as in Bitcoin Core's
coin selection research, the wallet is simulated: it receives deposits, makes
payments, and at every payment asks the algorithm under test which UTXOs to
spend.

## Algorithms

`coinselection.py` ports Bitcoin Core v29.0's algorithms from
[`src/wallet/coinselection.cpp`](https://github.com/bitcoin/bitcoin/blob/v29.0/src/wallet/coinselection.cpp)
and the parameters and the final choice from
[`src/wallet/spend.cpp`](https://github.com/bitcoin/bitcoin/blob/v29.0/src/wallet/spend.cpp)
(MIT licence):

| Function                  | Core                    | What it does                                                       |
| ------------------------- | ----------------------- | ------------------------------------------------------------------ |
| `select_coins_bnb`        | `SelectCoinsBnB`        | Branch and Bound: a changeless input set with the least waste      |
| `coin_grinder`            | `CoinGrinder`           | The lowest-weight input set that also funds a change budget        |
| `select_coins_srd`        | `SelectCoinsSRD`        | Single Random Draw                                                 |
| `knapsack_solver`         | `KnapsackSolver`        | The legacy stochastic subset sum                                   |
| `waste`                   | `RecalculateWaste`      | The waste metric                                                   |
| `choose_selection_result` | `ChooseSelectionResult` | Runs them all and keeps the least waste, as the Core wallet does   |
| `largest_first`           | (not Core's)            | The naive reference: largest coins first                           |

They differ from Core only where a simulation needs it: one UTXO per output
group, a seeded `random.Random` instead of `FastRandomContext`, every coin
confirmed (no bump fees), fees never subtracted from the payment.

## Fee rates

`data/feerates_3y.csv` holds three years of block fee rates, 5 December 2023 to
5 December 2026: 2,193 points, each the 10th, 50th and 90th percentile fee rate
(sat/vB) of about 50 blocks. It comes from the mempool.space public API,
[`/api/v1/mining/blocks/fee-rates/3y`](https://mempool.space/api/v1/mining/blocks/fee-rates/3y),
fetched on 5 December 2026. Runs read only the file, so they are reproducible
and work offline. To fetch it again (the window moves with the date):

```bash
poetry run python -m simulation.feerates
```

The API rounds fee rates to whole sat/vB, so its quietest medians read 0.

Scenario files from Core's coin selection simulations
([achow101/coin-selection-simulation](https://github.com/achow101/coin-selection-simulation))
are not used: that repository has no licence.

## Scenarios

`scenarios.py` draws deposits and payments with a fixed seed. Amounts are
log-normal around a median; a payment larger than half of what the wallet
still holds becomes a deposit. That keeps most payments fundable; one an
algorithm cannot fund (its fees so far, or Core's change budget, may leave too
little) is counted in the report's "Failed" column. The kth of N
events pays the median fee rate of history point k * len / N, so a run walks
through the three years in order, at Core v29's 1 sat/vB floor at least.

The three scenarios (`balanced`, `merchant`, `payouts`) are the `SCENARIOS`
specs in `scenarios.py`; the report prints each one's parameters above its
table.

## The simulation

`simulator.py` keeps the wallet's UTXOs, all P2WPKH (`WITH_CHANGE` in
`transactions.py`, and `P2WPKH_INPUT_VBYTES`). At each payment it asks the
algorithm under test (`selectors.py`) for inputs, with Core's parameters for
that payment (`CoinSelectionParams`): the change fee, the cost of change at
the discard fee rate, the minimum viable change, the long-term fee rate and a
random change target. Then it builds the transaction the same way for every
algorithm (`transactions.py`), with the library's fee formula: a change output
when the change left is at least the minimum viable change, otherwise none and
the excess goes to the miners. The waste MILP decides on the change output
itself, with Core's per-input fees, and keeps that decision
(`Choice.has_change`): at fractional fee rates the two can differ. At the
whole sat/vB rates of the scenarios they agree. A selection that would be over
Core's standard transaction weight counts as a failure.

The library takes part through its public API with a time limit, the same
sizing and the minimum viable change as its `min_change_sats`; each result keeps
its `is_optimal`. It runs twice: `SimpleCoinSelectionModel`, which minimises the
payment's fee and always creates change, and `WasteCoinSelectionModel`, which
minimises Core's waste metric with Core's long-term and discard fee rates and
change spend size for the payment, and may leave out the change output.

```bash
poetry run python -m simulation.report                  # every scenario
poetry run python -m simulation.report --scenario merchant --events 500 --seed 2
```

The report prints one markdown table per scenario. "Fees + spending the final
UTXOs" adds what spending every UTXO left at the end would cost at the
long-term fee rate: a wallet that pays less now by leaving more UTXOs behind
pays for them later. Selection times are the
Python ports', not Core's C++.
