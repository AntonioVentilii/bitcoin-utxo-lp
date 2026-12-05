# Reusability

Library entries are importable from `bitcoin_utxo_lp` unless marked private. Entries
marked (tests) are helpers inside the test suite, not part of the package.

| Name                                          | Where                     | What                                                                 |
| --------------------------------------------- | ------------------------- | -------------------------------------------------------------------- |
| `UTXO`                                        | `types.py:8`              | A spendable output: txid, vout, value in sats, input size in vbytes  |
| `TxSizing`                                    | `types.py:18`             | Fixed vbytes of the transaction: overhead, recipient and change outputs |
| `SelectionParams`                             | `types.py:33`             | Target, fee rate, minimum change and sizing for one run              |
| `Payment`                                     | `types.py:43`             | One recipient of a batch: amount in sats, output size in vbytes      |
| `BatchSelectionParams`                        | `types.py:51`             | Payments, fee rate, minimum change, overhead and change output for one batch |
| `SelectionResult`                             | `types.py:62`             | Selected UTXOs, change, fee, vbytes, `is_optimal`; `total_input_sats`, `total_output_sats` |
| `SimpleCoinSelectionModel`                    | `model.py:13`             | The single-payment model with a change output                        |
| `SimpleCoinSelectionModel.fixed_vbytes`       | `model.py:28`             | Overhead plus both outputs, in vbytes                                |
| `SimpleCoinSelectionModel.evaluate_fee_and_vbytes` | `model.py:151`       | Rounded vbytes and fee for any selection: the only fee formula       |
| `SimpleCoinSelectionModel.build` / `build_seed` | `model.py:63`, `model.py:116` | The exact MILP and the fast seed problem                        |
| `BatchCoinSelectionModel`                     | `model.py:164`            | Several payments and one change output in one transaction            |
| `BatchCoinSelectionModel.as_single_payment`   | `model.py:177`            | The single-payment model for the summed amounts and output sizes     |
| `SimpleMILPSolver`                            | `solver.py:16`            | Solves either model with CBC within an optional time limit           |
| `_read_selection` (private)                   | `solver.py:122`           | The UTXOs whose binary variable is set                               |
| `_remaining_seconds` (private)                | `solver.py:116`           | Time left before a deadline                                          |
| `_default_sizing` (tests)                     | `tests/test_unit_simple_model.py:19` | The 10 / 31 / 31 vbytes sizing the tests use              |
| `_stop_cbc_with` (tests)                      | `tests/test_unit_simple_model.py:146` | Replays a CBC early stop with a given `sol_status`       |
| `generate_cases` (tests)                      | `tests/utils/gen_cases.py` | Random feasible and infeasible cases for the fixture                |

In `simulation/` (not published; import from `simulation.<module>`):

| Name                                          | Where                     | What                                                                 |
| --------------------------------------------- | ------------------------- | -------------------------------------------------------------------- |
| `fee_for`                                     | `coinselection.py:69`     | Core's `CFeeRate::GetFee`: fee rate in sat/kvB times vbytes, rounded up |
| Core's constants (`CHANGE_LOWER`, `P2WPKH_INPUT_VBYTES`, ...) | `coinselection.py:32` | Values from Core v29.0, one place for the simulator          |
| `OutputGroup`, `OutputGroup.from_utxo`        | `coinselection.py:81`     | A library `UTXO` with its fee and long-term fee                      |
| `CoreSelection`                               | `coinselection.py:111`    | The groups an algorithm picked for a selection target                |
| `CoinSelectionParams`                         | `coinselection.py:134`    | Core's parameters for one payment: change fee, cost of change, minimum viable change, weight limits, selection target |
| `generate_change_target`, `get_change`, `waste` | `coinselection.py:183`  | Core's change budget, change amount and waste metric                 |
| `positive_groups`                             | `coinselection.py:218`    | The groups worth more than their fee                                 |
| `select_coins_bnb`, `coin_grinder`, `select_coins_srd`, `knapsack_solver`, `largest_first` | `coinselection.py:232` | The algorithms |
| `choose_selection_result`                     | `coinselection.py:632`    | What the Core wallet does: every algorithm, least waste wins         |
| `FeeRatePoint`, `load_feerates`               | `feerates.py:26`, `feerates.py:60` | The saved fee rate history, oldest first                    |
| `SCENARIOS`, `generate_scenario`             | `scenarios.py:59`, `scenarios.py:92` | The scenario specs and the seeded generator               |
| `WITH_CHANGE`, `CHANGELESS`                   | `simulator.py:48`         | The P2WPKH `TxSizing` of the simulated transactions                  |
| `selectors`                                   | `simulator.py:201`        | Every algorithm the report compares, the MILP included               |
| `build_transaction`                           | `simulator.py:240`        | Fee and change of a payment from its inputs, the same for every algorithm |
| `simulate`, `SimulationResult`                | `simulator.py:325`, `simulator.py:269` | One scenario with one algorithm, and its totals         |
