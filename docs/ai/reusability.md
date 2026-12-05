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
