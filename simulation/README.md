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
