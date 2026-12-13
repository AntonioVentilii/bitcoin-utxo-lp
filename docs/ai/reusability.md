# Reusability

Library entries are importable from `bitcoin_utxo_lp` unless marked private. Entries
marked (tests) are helpers inside the test suite, not part of the package.

| Name                                          | Where                     | What                                                                 |
| --------------------------------------------- | ------------------------- | -------------------------------------------------------------------- |
| `UTXO`                                        | `types.py:10`              | A spendable output: txid, vout, value in sats, input size in vbytes  |
| `TxSizing`                                    | `types.py:20`             | Fixed vbytes of the transaction: overhead, recipient and change outputs |
| `SelectionParams`                             | `types.py:35`             | Target, fee rate, minimum change and sizing for one run              |
| `Payment`                                     | `types.py:45`             | One recipient of a batch: amount in sats, output size in vbytes      |
| `BatchSelectionParams`                        | `types.py:53`             | Payments, fee rate, minimum change, overhead and change output for one batch |
| `SelectionResult`                             | `types.py:64`             | Selected UTXOs, change, fee, vbytes, `is_optimal`; `total_input_sats`, `total_output_sats` |
| `WasteEvaluation`                             | `types.py:84`             | The transaction a selection makes under the waste model: change, excess, fee, vbytes, waste |
| `SavedCase`                                   | `types.py:110`            | One case of a saved cases file: UTXOs, `SelectionParams`, expected outcome |
| `CaseOutcome`                                 | `types.py:105`            | `"feasible"` or `"infeasible"`: what a saved case expects; the generator writes it too |
| `load_cases`, `CASES_FORMAT_VERSION`          | `cases.py:12`, `cases.py:9` | Reads a JSON cases file of that format version into `SavedCase`s: the one reader of the fixture |
| `SelectionProblem`, `ChangeProblem` (private to the package) | `types.py:120`, `types.py:123` | The two shapes the models' `build*` methods return: (problem, x_vars), and with the change, fee and vbytes too |
| `round_fee_and_vbytes` (private to the package) | `model.py:19`           | Rounded fee and vbytes for a size at a fee rate: the only fee formula |
| `_fee_sats` (private)                         | `waste_model.py:212`     | The fee alone, through `round_fee_and_vbytes`: the waste model's input and change fees |
| `SimpleCoinSelectionModel`                    | `model.py:30`             | The single-payment model with a change output                        |
| `SimpleCoinSelectionModel.fixed_vbytes`       | `model.py:41`             | Overhead plus both outputs, in vbytes                                |
| `SimpleCoinSelectionModel.evaluate_fee_and_vbytes` | `model.py:257`       | Rounded vbytes and fee for any selection, through `round_fee_and_vbytes` |
| `SimpleCoinSelectionModel.build` / `build_seed` | `model.py:76`, `model.py:177` | The exact MILP and the fast seed problem                        |
| `SimpleCoinSelectionModel.greedy_seed` / `WasteCoinSelectionModel.greedy_seed` | `model.py:207`, `waste_model.py:206` | A selection that meets `build_seed`'s constraint without CBC, the fallback when the seed pass times out |
| `BatchCoinSelectionModel`                     | `model.py:267`            | Several payments and one change output in one transaction            |
| `BatchCoinSelectionModel.as_single_payment`   | `model.py:280`            | The single-payment model for the summed amounts and output sizes     |
| `WasteCoinSelectionModel`                     | `waste_model.py:26`       | Minimises Bitcoin Core's waste metric, with or without a change output |
| `WasteCoinSelectionModel.evaluate`            | `waste_model.py:102`      | The least-waste transaction a selection funds, or None               |
| `WasteCoinSelectionModel.build_changeless` / `build_with_change` | `waste_model.py:157`, `waste_model.py:145` | The exact problems without and with a change output; their objective is the waste |
| `WasteCoinSelectionModel.with_change_model`   | `waste_model.py:56`       | The simple model of the transaction with change (change at least 1 sat) |
| `WasteCoinSelectionModel.cost_of_change`      | `waste_model.py:96`       | Change output fee now plus its spend at the discard rate             |
| `DEFAULT_LONG_TERM_FEE_RATE_SAT_PER_VB`, `DEFAULT_DISCARD_FEE_RATE_SAT_PER_VB` | `waste_model.py:19`, `waste_model.py:22` | Bitcoin Core's defaults for the waste model's rates |
| `SimpleMILPSolver`                            | `solver.py:29`            | Solves the simple and batch models with CBC within an optional time limit |
| `WasteMILPSolver`                             | `solver.py:88`             | Solves the waste model's two problems with the same time limit, seed and `is_optimal` |
| `_seed_selection`, `_solve_exact` (private)   | `solver.py:180`, `solver.py:202` | The seed pass and the exact pass with its fallback, shared by both solvers |
| `_solve_optional` (private)                   | `solver.py:222`           | The exact pass for a problem that may have no selection: none, and whether that is proven |
| `_warm_start` (private)                       | `solver.py:156`           | Sets a seed and its rounded fee and vbytes as the initial values of `build()`; CBC completes the rest |
| `_EXACT_CBC_OPTIONS` (private)                | `solver.py:25`            | CBC's options for every exact pass (Gomory cuts off)                 |
| `_read_selection` (private)                   | `solver.py:262`           | The UTXOs whose binary variable is set                               |
| `_remaining_seconds` (private)                | `solver.py:256`           | Time left before a deadline                                          |
| `_default_sizing` (tests)                     | `tests/test_unit_simple_model.py:20` | The 10 / 31 / 31 vbytes sizing the tests use              |
| `_one_utxo_case` (tests)                      | `tests/test_unit_simple_model.py:28` | One 68 vB input at 1 sat/vB, fee 140: the case worked out by hand |
| `_mixed_utxos`, `_mixed_case` (tests)         | `tests/test_unit_simple_model.py:40`, `tests/test_unit_simple_model.py:50` | Four inputs of different values and sizes, and the 60,000 sat payment from them |
| `_two_of_three_case` (tests)                  | `tests/test_unit_simple_model.py:59` | Three equal inputs, any two of which fund the payment |
| `_stop_cbc_with` (tests)                      | `tests/test_unit_simple_model.py:153` | Replays a CBC early stop with a given `sol_status`       |
| `_two_inputs_case` (tests)                    | `tests/test_waste_model.py:44` | Two inputs, either of which funds the 20,000 sat payment, at a given fee rate |
| `generate_cases` (tests)                      | `tests/utils/gen_cases.py` | Random feasible and infeasible cases for the fixture, written in `CASES_FORMAT_VERSION` |

In `simulation/` (not published; import from `simulation.<module>`):

| Name                                          | Where                     | What                                                                 |
| --------------------------------------------- | ------------------------- | -------------------------------------------------------------------- |
| `fee_for`                                     | `coinselection/groups.py:53` | Core's `CFeeRate::GetFee`: fee rate in sat/kvB times vbytes, rounded up |
| Core's constants (`CHANGE_LOWER`, `P2WPKH_INPUT_VBYTES`, ...) | `coinselection/groups.py:17` | Values from Core v29.0, one place for the simulator          |
| `OutputGroup`, `OutputGroup.from_utxo`        | `coinselection/groups.py:65` | A library `UTXO` with its fee and long-term fee                      |
| `CoreSelection`                               | `coinselection/groups.py:95` | The groups an algorithm picked for a selection target                |
| `CoinSelectionParams`                         | `coinselection/spend.py:32` | Core's parameters for one payment: change fee, cost of change, minimum viable change, weight limits, selection target |
| `generate_change_target`, `get_change`, `waste` | `coinselection/groups.py:117` | Core's change budget, change amount and waste metric                 |
| `positive_groups`                             | `coinselection/spend.py:81` | The groups worth more than their fee                                 |
| `select_coins_bnb`, `coin_grinder`            | `coinselection/search.py:21` | Core's exhaustive searches |
| `select_coins_srd`, `knapsack_solver`, `largest_first` | `coinselection/approximate.py:23` | Single Random Draw, Knapsack, and the largest-first reference |
| `choose_selection_result`                     | `coinselection/spend.py:99` | What the Core wallet does: every algorithm, least waste wins         |
| `FeeRatePoint`, `load_feerates`               | `feerates.py:26`, `feerates.py:62` | The saved fee rate history, oldest first                    |
| `SCENARIOS`, `generate_scenario`             | `scenarios.py:59`, `scenarios.py:92` | The scenario specs and the seeded generator               |
| `WITH_CHANGE`, `CHANGELESS`                   | `transactions.py:26`      | The P2WPKH `TxSizing` of the simulated transactions                  |
| `_milp_params` (private)                      | `selectors.py:154`        | The library's `SelectionParams` for a payment, with Core's minimum viable change |
| `MILPSelector`, `WasteMILPSelector`           | `selectors.py:165`, `selectors.py:189` | The library's fee and waste models as selectors        |
| `selectors`                                   | `selectors.py:226`        | Every algorithm the report compares, both MILPs included             |
| `Choice`                                      | `selectors.py:35`         | An algorithm's inputs, whether it proved them best, its change decision if it made one |
| `build_transaction`, `transaction_for`        | `transactions.py:81`, `transactions.py:93` | Fee and change of a payment from its inputs, the same formula for every algorithm; `transaction_for` keeps a choice's own change decision |
| `simulate`, `SimulationResult`                | `simulator.py:101`, `simulator.py:45` | One scenario with one algorithm, and its totals         |
