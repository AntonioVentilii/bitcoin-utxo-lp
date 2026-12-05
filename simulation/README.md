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
