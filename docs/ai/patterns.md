# Patterns

- **Frozen, slotted dataclasses** for every type and for the model and solver
  (`src/bitcoin_utxo_lp/types.py:7`, `src/bitcoin_utxo_lp/model.py:12`,
  `src/bitcoin_utxo_lp/solver.py:15`). No mutable state; a solver is configured once.
- **Models build, solvers run.** A model returns the PuLP problem and its variables
  (`model.py:63` `build`, `model.py:116` `build_seed`) and never calls CBC. The solver
  calls CBC, reads the variables and builds the result (`solver.py:32`).
- **One place for fee rounding.** `evaluate_fee_and_vbytes` (`model.py:151`) is the only
  code that rounds vbytes and fees. The MILP mirrors it with integer variables, and the
  solver recomputes the reported figures with it after solving.
- **Status from `sol_status`.** `solver.py:70` checks `prob.sol_status` against
  `_FOUND` (`solver.py:12`); `LpStatus` cannot tell a proven optimum from a time-limited
  one.
- **Shared deadline.** `time_limit_seconds` covers every CBC run of one `solve`; each run
  gets the time left and is skipped once it is spent (`solver.py:60`).
- **Warm start.** A fast seed problem (`build_seed`) finds a valid selection first, and
  its values seed the exact model (`solver.py:51`).
- **A new formulation maps onto an existing one when it can.** A batch with one change
  output sees its payments only through their totals, so `BatchCoinSelectionModel`
  (`model.py:164`) builds the single-payment model for them (`as_single_payment`,
  `model.py:177`) instead of a second copy of the constraints, and the solver maps a
  batch first (`solver.py:35`). A formulation that changes the shape of the transaction
  (no change output, several change outputs) needs its own `build` and `build_seed`.
- **Errors.** Invalid parameters raise `ValueError` while building (`model.py:36`). No
  selection at all raises `RuntimeError` from the solver (`solver.py:77`). Nothing is
  swallowed.

## Anti-patterns in the code today

- `total_input_vbytes` (`types.py:81`) is not used or exported: dead code. Do not call it;
  sum vbytes through the model.
- The canister (`canisters/backend/main.py`) still holds template leftovers
  (`set_message`, `get_entries`, the stable storage). Do not copy them.
- Tests and examples repeat the same `TxSizing(10.0, 31.0, 31.0)`; see
  [testing.md](./testing.md) before adding another copy.
