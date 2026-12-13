# Testing

`poetry run pytest` runs everything in a few seconds. CBC comes with PuLP; nothing else is
needed. `make test` calls bare `pytest`, unlike the other Makefile targets, so it only uses
the project's environment when run inside it.

| File                                     | What it proves                                                              |
| ---------------------------------------- | --------------------------------------------------------------------------- |
| `tests/test_unit_simple_model.py`        | Known cases by hand, fractional fee rates, the seed pass and the greedy seed, time-limit paths |
| `tests/test_batch_model.py`              | Batches by hand, their invariants, invalid batches, batch against one by one |
| `tests/test_waste_model.py`              | The waste model by hand: consolidation, one input, changeless, its limit, rounding, time limit |
| `tests/test_optimality_exhaustive.py`    | The solver's fee equals the best of every subset, at several fee rates, for one payment and for batches of 2 and 3, and on random wallets of 1 to 500 BTC per input |
| `tests/test_optimality_exhaustive_waste.py` | The waste solver's waste, written out again in the test, equals the best of every subset; also on random wallets of 1 to 500 BTC per input and on cases CBC once got wrong |
| `tests/test_cases_v1.py`                 | `load_cases` on small written files, and invariants on the saved fixture cases |
| `tests/test_properties_hypothesis.py`    | Invariants on random cases (Hypothesis)                                     |
| `tests/test_simple_model.py`, `test_smoke.py` | Import and a minimal solve                                             |
| `tests/test_simulation_coinselection.py` | The ported Core algorithms on cases by hand |
| `tests/test_simulation_coinselection_exhaustive.py` | BnB and CoinGrinder against every subset of small random pools |
| `tests/test_simulation_feerates.py`      | The request and parsing (with `urlopen` mocked), saving and loading the fee rates, the saved file's shape |
| `tests/test_simulation_scenarios.py`     | Scenarios are reproducible, fundable, and follow the fee history           |
| `tests/test_simulation_simulator.py`     | Transactions by hand, non-standard weight rejected; every algorithm gets the same change targets and conserves value on every scenario; the waste MILP finds Core's changeless match and keeps its change decision; the report |

How tests are written here:

- Through the public API (`SimpleMILPSolver().solve(SimpleCoinSelectionModel(...))`) and
  the result's invariants: inputs equal target plus fee plus change, change at least the
  minimum, fee equal to the rounded formula.
- Never assert one specific selection when another has the same fee and vbytes: assert
  the count or the invariants.
- A real time limit is not reproducible. To test a time-limited path, replay what PuLP
  reports with `_stop_cbc_with` (`tests/test_unit_simple_model.py:153`) or a monkeypatched
  `pulp.LpProblem.solve`.
- A change to what a solver selects adds its case to that solver's exhaustive test. A
  case CBC got wrong goes in as it was found, with what went wrong in a comment.
- Reuse `_default_sizing` and the cases beside it in `tests/test_unit_simple_model.py`
  (`_one_utxo_case`, `_mixed_case`, `_two_of_three_case`) rather than writing them again.
