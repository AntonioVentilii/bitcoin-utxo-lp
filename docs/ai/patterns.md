# Patterns

- **Frozen, slotted dataclasses** for every type and for the model and solver
  (`src/bitcoin_utxo_lp/types.py:7`, `src/bitcoin_utxo_lp/model.py:22`,
  `src/bitcoin_utxo_lp/solver.py:16`). No mutable state; a solver is configured once.
- **Models build, solvers run.** A model returns the PuLP problem and its variables
  (`model.py:69` `build`, `model.py:122` `build_seed`) and never calls CBC. The solver
  calls CBC, reads the variables and builds the result (`solver.py:33`). Both solvers run
  the same path: `_seed_selection` (`solver.py:137`), then `_solve_exact`
  (`solver.py:152`), which a new solver reuses rather than copies.
- **One place for fee rounding.** `round_fee_and_vbytes` (`model.py:12`) is the only
  code that rounds vbytes and fees; `evaluate_fee_and_vbytes` (`model.py:157`) and every
  fee of the waste model go through it. The MILP mirrors it with integer variables, and
  the solver recomputes the reported figures with it after solving.
- **Status from `sol_status`.** `solver.py:176` checks `prob.sol_status` against
  `_FOUND` (`solver.py:12`); `LpStatus` cannot tell a proven optimum from a time-limited
  one.
- **Shared deadline.** `time_limit_seconds` covers every CBC run of one `solve`; each run
  gets the time left and is skipped once it is spent (`solver.py:167`).
- **Warm start.** A fast seed problem (`build_seed`) finds a valid selection first, and
  its values seed the exact model (`solver.py:43`).
- **A new formulation maps onto an existing one when it can.** A batch with one change
  output sees its payments only through their totals, so `BatchCoinSelectionModel`
  (`model.py:167`) builds the single-payment model for them (`as_single_payment`,
  `model.py:180`) instead of a second copy of the constraints, and the solver maps a
  batch first (`solver.py:36`). A formulation that changes the shape of the transaction
  (no change output, several change outputs) needs its own `build` and `build_seed`, in
  a module of its own, as `WasteCoinSelectionModel` (`waste_model.py:38`) has.
- **A choice the transaction makes is a binary, the result comes from the selection.**
  The waste model decides with `has_change` whether the change output exists, with
  big-M bounds on change and excess (`waste_model.py:184`). Its integer vbytes and fee
  are held on their ceilings from both sides (`_CEIL_MARGIN`), so a fee cannot be pushed
  up to hide excess. After solving, `evaluate` (`waste_model.py:109`) rebuilds the
  transaction from the selection alone, and the solver reports that.
- **Errors.** Invalid parameters raise `ValueError` while building (`model.py:45`). No
  selection at all raises `RuntimeError` from the solver (`solver.py:180`). Nothing is
  swallowed.

## Anti-patterns in the code today

- `total_input_vbytes` (`types.py:81`) is not used or exported: dead code. Do not call it;
  sum vbytes through the model.
- The canister (`canisters/backend/main.py`) still holds template leftovers
  (`set_message`, `get_entries`, the stable storage). Do not copy them.
- Tests and examples repeat the same `TxSizing(10.0, 31.0, 31.0)`; see
  [testing.md](./testing.md) before adding another copy.
