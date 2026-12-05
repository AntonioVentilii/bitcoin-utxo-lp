# Change the model or the solver

The most common change in the history (`model`, `solver`, the fixes of #14 and #15).

1. Change the formulation in `src/bitcoin_utxo_lp/model.py`. Keep fee rounding in
   `evaluate_fee_and_vbytes`; if the MILP needs the rounded figures, model them as
   integer variables as `build` does.
2. Change how CBC is run in `src/bitcoin_utxo_lp/solver.py`. Read `sol_status`, respect
   the shared deadline, keep `is_optimal` honest.
3. Add the case that motivated the change to `tests/test_unit_simple_model.py`, and to
   the exhaustive test if it is about which selection is best.
4. Run `examples/large_number_of_utxos.py` before and after when speed may change, and
   put both timings in the pull request body.
5. Update the README section "Optimisation Models" and [patterns.md](../patterns.md). If
   `SelectionResult` changed, update the canister's result type too.
