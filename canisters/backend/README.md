# backend canister

An experimental Internet Computer canister, built with [Kybra](https://demergent-labs.github.io/kybra/),
that exposes the library's simple model as one query, `solve_utxo_selection`. It takes
UTXOs and `SelectionParams` and returns the selected UTXOs with their fee and change,
or an error.

The library solves with CBC, which runs as a subprocess, and a canister cannot start
one, so the query cannot find a selection on the IC today. See
[governance](../../docs/ai/governance.md) before changing or deploying it.
