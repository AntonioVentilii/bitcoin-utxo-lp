# Structure

```
src/bitcoin_utxo_lp/
  types.py        plain data: UTXO, TxSizing, SelectionParams, Payment,
                  BatchSelectionParams, SelectionResult, WasteEvaluation, SavedCase;
                  and the shapes of the problems the models build
  cases.py        reads saved cases files (the fixture's JSON format) into SavedCase
  model.py        builds the PuLP problems from the types; owns fee rounding
  waste_model.py  the waste model, with or without a change output
  solver.py       runs CBC on a model and turns the answer into a SelectionResult
  __init__.py     the public API: everything a caller imports, and only that
tests/            one file per concern, fixtures/ for saved cases, utils/ for generators
examples/         runnable scripts, one scenario each, using only the public API
canisters/        experimental IC canister wrapping the solver (see governance)
simulation/       coin selection simulator, outside the published package
  coinselection/    Bitcoin Core v29.0's coin selection ported (MIT), plus largest-first:
    groups.py       output groups, selection results, fees, change and waste; Core's constants
    search.py       BnB and CoinGrinder
    approximate.py  SRD, Knapsack and largest-first
    spend.py        Core's parameters for a payment and the choice between results
  feerates.py       fetches (once) and loads the historical fee rates
  scenarios.py      seeded synthetic deposits and payments over the fee history
  selectors.py      every algorithm a report compares, behind one Selector interface
  transactions.py   builds a payment's transaction from its inputs, the same for every algorithm
  simulator.py      the wallet: runs a scenario with one algorithm and totals the result
  report.py         every algorithm on every scenario, as markdown tables
  data/             saved inputs: feerates_3y.csv, never edited by hand
  COPYING-bitcoin-core  Bitcoin Core's MIT licence, kept for the port in coinselection/
```

Dependencies point one way: `solver.py` imports `waste_model.py`, which imports
`model.py`, which imports `types.py`; `cases.py` imports `types.py`; `types.py` imports
nothing from the package.
Tests, examples, the canister and `simulation/` import from `bitcoin_utxo_lp`, never
from a submodule. Nothing in `src/` imports `simulation/`.

Where new code goes:

- A new data type a caller sees: `types.py`, exported from `__init__.py`.
- A new formulation of the problem: a new model class in `model.py`, exported from
  `__init__.py`, as `BatchCoinSelectionModel` is. When `model.py` holds a model with its
  own constraints beside `SimpleCoinSelectionModel`, give it a module of its own, as
  `waste_model.py` is.
- A new way of running a model: `solver.py`.
- Code that only measures or compares the library (a baseline algorithm, a scenario, a
  report): `simulation/`, run as `python -m simulation.<module>`. Its tests are
  `tests/test_simulation_*.py`.
- A new top-level folder (a benchmark): ask the owner first
  ([rule 7](./code-standard.md)).
  The owner approved `simulation/`.
