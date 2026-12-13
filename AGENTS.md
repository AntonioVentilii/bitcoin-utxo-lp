# bitcoin-utxo-lp

A Python library that picks which Bitcoin UTXOs fund a payment, as a mixed-integer
linear program solved by CBC through PuLP. It only selects: it never builds, signs or
broadcasts a transaction. Published on PyPI as `bitcoin-utxo-lp`. User-facing docs are
in [README.md](README.md).

## The code standard

Every change follows the [code standard](./docs/ai/code-standard.md). The pages in [docs/ai/](docs/ai/README.md) add only what is specific to
this repository.

When two sources disagree, the truth hierarchy in the code standard decides.

## Commands

Python 3.11 or later and Poetry.

| Command                                 | What it does                                  |
| --------------------------------------- | --------------------------------------------- |
| `poetry install`                        | Install the library and the dev tools         |
| `make format`                           | black, ruff format, toml-sort (rewrites files) |
| `make lint`                             | ruff check with fixes                         |
| `make typecheck`                        | mypy, strict, over the whole repository       |
| `make test`                             | bare `pytest`: run it inside the Poetry environment, or use `poetry run pytest` |
| `make gate`                             | The quality gate: ruff's limits and baseline, duplicates (jscpd, needs Node), file length |
| `poetry run python tests/utils/gen_cases.py` | Regenerate `tests/fixtures/cases_v1.json` |
| `poetry run python -m simulation.feerates` | Fetch the fee rate history again into `simulation/data/` |
| `poetry run python -m simulation.report` | Run the coin selection simulation and print the markdown report (a few minutes) |

CI runs the same gates in check-only mode ([pr-and-ci.md](docs/ai/pr-and-ci.md)).

## Layout

```
src/bitcoin_utxo_lp/   the library: types.py, model.py, waste_model.py, solver.py, cases.py, public API in __init__.py
tests/                 pytest suites, fixtures/ and utils/gen_cases.py
examples/              runnable scripts, one scenario each
canisters/backend/     experimental Internet Computer canister (Kybra); see governance
simulation/            coin selection simulator against Bitcoin Core's algorithms; not published
.github/workflows/     ci.yml and pr-title.yml on every pull request, release-please.yml on main, publish.yml on v* tags
.github/scripts/       the quality gate's checks: the ruff baseline and file length
.github/actions/       needs_success, which checks-pass uses to fail unless every CI job succeeded
```

## Specific to this repository

- Fees are rounded up to whole vbytes and whole sats as wallets do. The rounding lives
  in one place, `round_fee_and_vbytes` (`src/bitcoin_utxo_lp/model.py:19`), which
  `evaluate_fee_and_vbytes` and the waste model call, and the MILP models the same
  integers. Never compute a fee another way in library code.
- A solver result says whether it is proven optimal (`SelectionResult.is_optimal`). Read
  PuLP's `sol_status`, never `LpStatus`, which says "Optimal" after a time limit too.
- Any change to what a solver selects keeps the exhaustive tests in
  `tests/test_optimality_exhaustive.py` (fee and batch) and
  `tests/test_optimality_exhaustive_waste.py` (waste) passing: they are the proof of
  optimality.

## Before you start

| You are about to                         | Read first                                                     |
| ---------------------------------------- | -------------------------------------------------------------- |
| change the model, the solver or a result | [patterns.md](docs/ai/patterns.md), [workflows/change-the-model.md](docs/ai/workflows/change-the-model.md) |
| add a type, helper or constant           | [reusability.md](docs/ai/reusability.md)                       |
| add a file or a folder                   | [structure.md](docs/ai/structure.md)                           |
| add or change tests                      | [testing.md](docs/ai/testing.md)                               |
| touch CI, the release or the canister    | [governance.md](docs/ai/governance.md)                         |
| open a pull request                      | [pr-and-ci.md](docs/ai/pr-and-ci.md)                           |

## Keeping these docs true

A change that adds a pattern, a shared piece of code, a command or a recurring kind of
change updates the matching page in the same pull request. The map of which page covers
what is in [governance.md](docs/ai/governance.md#meta-update-map).
