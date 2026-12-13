# backend canister

An experimental Internet Computer canister, built with [Kybra](https://demergent-labs.github.io/kybra/),
that exposes the library's simple model as one query, `solve_utxo_selection`: UTXOs and
`SelectionParams` in, the selection or an error out.

The library solves with CBC, which runs as a subprocess, and a canister cannot start
one, so the query cannot find a selection on the IC today. See
[governance](../../docs/ai/governance.md) before changing or deploying it.
