# Patterns

- **Frozen, slotted dataclasses** for every type and for the model and solver
  (`src/bitcoin_utxo_lp/types.py:7`, `src/bitcoin_utxo_lp/model.py:22`,
  `src/bitcoin_utxo_lp/solver.py:22`). No mutable state; a solver is configured once.
- **Models build, solvers run.** A model returns the PuLP problem and its variables
  (`model.py:69` `build`, `model.py:180` `build_seed`) and never calls CBC. The solver
  calls CBC, reads the variables and builds the result (`solver.py:42`). Both solvers run
  the same path: `_seed_selection` (`solver.py:183`), `_warm_start` (`solver.py:153`),
  then `_solve_exact` (`solver.py:205`), or `_solve_optional` (`solver.py:225`) for a
  problem that may have no selection; a new solver reuses them rather than copies.
- **One place for fee rounding.** `round_fee_and_vbytes` (`model.py:12`) is the only
  code that rounds vbytes and fees; `evaluate_fee_and_vbytes` (`model.py:261`) and every
  fee of the waste model go through it. The MILP mirrors it with integer variables, and
  the solver recomputes the reported figures with it after solving.
- **Status from `sol_status`.** `solver.py:252` checks `prob.sol_status` against
  `_FOUND` (`solver.py:13`); `LpStatus` cannot tell a proven optimum from a time-limited
  one.
- **Shared deadline.** `time_limit_seconds` covers every CBC run of one `solve`; each run
  gets the time left and is skipped once it is spent (`solver.py:239`).
- **Warm start.** A fast seed problem (`build_seed`) finds a valid selection first, and
  the selection and its rounded fee and vbytes seed the exact model (`solver.py:55`);
  CBC completes the balance's carry and change digits. When CBC finds no seed in the time
  left (on a very large set its presolve alone can take seconds), the model's
  `greedy_seed` stands in, with the same constraint and no CBC (`solver.py:183`): a
  time limit never ends a solve with no selection when one meets the seed's margin.
  Without the warm start the fee model hits its time limit far more often in
  `simulation/`, so it stays.
- **A new formulation maps onto an existing one when it can.** A batch with one change
  output sees its payments only through their totals, so `BatchCoinSelectionModel`
  (`model.py:271`) builds the single-payment model for them (`as_single_payment`,
  `model.py:284`) instead of a second copy of the constraints, and the solver maps a
  batch first (`solver.py:45`). A formulation that changes the shape of the transaction
  (no change output, several change outputs) needs its own `build` and `build_seed`, in
  a module of its own, as `WasteCoinSelectionModel` (`waste_model.py:20`) has. Its
  problem with change is the simple model's `build` with the waste as objective
  (`build_with_change`, `waste_model.py:149`), not a copy.
- **One problem per shape of transaction, the result comes from the selection.** The
  waste model builds a problem without a change output (`build_changeless`,
  `waste_model.py:169`) and one with it (`build_with_change`), and the solver keeps the
  lesser waste (`solver.py:112`). No binary with big-M bounds chooses the shape: those
  bounds grow with the wallet's value, and CBC then proved worse selections optimal.
  The waste and the changeless window use per-input fees rounded as Bitcoin Core rounds
  them, so they are linear with whole-sat coefficients and need no margin; the rounded
  fee and vbytes appear only as lower bounds, for the minimum change. Never bound a
  ceiling from above with a fixed epsilon: a product a hair above a whole sat makes it
  infeasible. After solving, `evaluate` (`waste_model.py:106`) rebuilds the transaction
  from the selection alone, and the solver reports that.
- **Exact to the sat on large wallets.** CBC's tolerances are absolute once it scales a
  row, and a wallet of hundreds of bitcoin puts values near 1e11 sats in the balance
  next to a single sat. `build` writes the balance in two digits of base B, near the
  square root of the largest amount (`_balance_in_digits`, `model.py:123`): one row per
  digit and an integer carry between them, so no coefficient exceeds about the square
  root, and the change digits are continuous, whole through the integers in their rows.
  Both models get it, the waste model through `build_with_change`. `build` also bounds
  the fee and vbytes by their values with every UTXO: the waste objective does not push
  them down, and left free they drift to sizes where whole sats blur. Give no big-M a
  bound that grows with the wallet, and write a window as one bounded variable rather
  than two rows on the same sum (CBC 2.10's preprocessing called such a pair infeasible,
  `waste_model.py:187`). The exact passes run with CBC's Gomory cuts off
  (`_EXACT_CBC_OPTIONS`, `solver.py:19`): warm-started, they cut off every selection
  better than the seed, and CBC reported the seed as optimal. Turning off the TwoMir
  cuts too made `simulation/` four times slower, and a continuous change in one row was
  as slow and still wrong on some wallets. The large-value tests in
  `tests/test_optimality_exhaustive.py`, one per solver, prove it.
- **Errors.** Invalid parameters raise `ValueError` while building (`model.py:45`). No
  selection at all raises `RuntimeError` from the solver (`solver.py:219`,
  `solver.py:139`). Nothing is
  swallowed.

## Anti-patterns in the code today

- `total_input_vbytes` (`types.py:103`) is not used or exported: dead code. Do not call it;
  sum vbytes through the model.
- The canister (`canisters/backend/main.py`) still holds template leftovers
  (`set_message`, `get_entries`, the stable storage). Do not copy them.
- Tests and examples repeat the same `TxSizing(10.0, 31.0, 31.0)`; see
  [testing.md](./testing.md) before adding another copy.
