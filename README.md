# bitcoin-utxo-lp

[![PyPI](https://img.shields.io/pypi/v/bitcoin-utxo-lp)](https://pypi.org/project/bitcoin-utxo-lp/)
[![Python](https://img.shields.io/pypi/pyversions/bitcoin-utxo-lp)](https://pypi.org/project/bitcoin-utxo-lp/)
[![CI](https://github.com/AntonioVentilii/bitcoin-utxo-lp/actions/workflows/ci.yml/badge.svg)](https://github.com/AntonioVentilii/bitcoin-utxo-lp/actions/workflows/ci.yml)
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)][colab]

**Provably optimal Bitcoin coin selection.** Give it your UTXOs and a payment: it
returns the inputs that cost the least, and tells you whether it has *proved* that
no other subset of your UTXOs does better.

```bash
pip install bitcoin-utxo-lp
```

Or [try it in your browser][colab], with nothing to install: a notebook on Google Colab
with your own coins, the two models side by side and a batch payment.

[colab]: https://colab.research.google.com/github/AntonioVentilii/bitcoin-utxo-lp/blob/main/examples/try_it.ipynb

```python
from bitcoin_utxo_lp import UTXO, SelectionParams, TxSizing
from bitcoin_utxo_lp import SimpleCoinSelectionModel, SimpleMILPSolver

utxos = [
    UTXO(txid="a" * 64, vout=0, value_sats=12_000, input_vbytes=68.0),
    UTXO(txid="b" * 64, vout=1, value_sats=25_000, input_vbytes=68.0),
    UTXO(txid="c" * 64, vout=2, value_sats=40_000, input_vbytes=58.0),
    UTXO(txid="d" * 64, vout=3, value_sats=9_500, input_vbytes=91.0),
    UTXO(txid="e" * 64, vout=4, value_sats=70_000, input_vbytes=68.0),
    UTXO(txid="f" * 64, vout=5, value_sats=110_000, input_vbytes=148.0),
]
params = SelectionParams(
    target_sats=83_000,
    fee_rate_sat_per_vb=3.0,
    min_change_sats=546,
    sizing=TxSizing(
        base_overhead_vbytes=10.0,
        recipient_output_vbytes=31.0,
        change_output_vbytes=31.0,
    ),
)

result = SimpleMILPSolver().solve(SimpleCoinSelectionModel(utxos, params))
print([u.value_sats for u in result.selected], result.fee_sats, result.is_optimal)
```

```
[40000, 70000] 594 True
```

Two inputs, 198 vB, 594 sats of fee, and a proof that no other combination of the six
pays less.

---

## Contents

- [Why use it](#why-use-it)
- [Who it is for](#who-it-is-for)
- [Results against Bitcoin Core](#results-against-bitcoin-core)
- [Performance](#performance)
- [Recipes](#recipes)
- [Core Concepts](#core-concepts)
- [Optimisation Models](#optimisation-models)
- [Solution Object](#solution-object)
- [Guarantees and tests](#guarantees-and-tests)
- [Development](#development)

## Why use it

- **Proven, not guessed.** Wallets pick inputs with heuristics: Bitcoin Core runs
  Branch and Bound, CoinGrinder, Knapsack and a random draw, and keeps the best of what
  they found. This library writes the choice as a mixed-integer linear program and
  solves it with CBC. When `is_optimal` is `True`, no other subset of your UTXOs is
  cheaper.
- **Fees exact to the sat.** Vbytes and fees are rounded up to whole units inside the
  model, as wallets round them, so the fee you are shown is the fee you pay, at
  fractional rates such as 3.7 sat/vB too.
- **It can think about tomorrow's fees.** The waste model minimises Bitcoin Core's own
  waste metric: it consolidates small coins while fees are low, spends as few inputs as
  it can while they are high, and leaves out the change output when a selection matches
  the payment closely enough.
- **One transaction for many recipients.** A batch pays the overhead and the change
  output once.
- **Selection only.** No keys, no signing, no network. Your UTXO set never leaves your
  process.

## Who it is for

| You run                                         | Use                        | What you get                                                                                                   |
| ----------------------------------------------- | -------------------------- | -------------------------------------------------------------------------------------------------------------- |
| An exchange or custodian paying withdrawals     | `BatchCoinSelectionModel`  | One transaction for many payouts. Five withdrawals at 12.3 sat/vB: 3,555 sats batched, 8,562 sent one by one    |
| A merchant or processor receiving many payments | `WasteCoinSelectionModel`  | Small coins merged while fees are cheap, so the wallet ends with a handful of UTXOs instead of hundreds        |
| A wallet with its own coin selection            | either model               | A reference: run it on the same UTXOs and see how far your heuristic is from the proven optimum                |
| Research on coin selection                      | `simulation/`              | Bitcoin Core's algorithms ported to Python, three years of real fee rates, and a reproducible report           |

Free to try and evaluate, and for academic or non-profit research; a business running it
in production needs a commercial licence ([License](#license)).

**When not to use it.** For a personal wallet with a few dozen UTXOs, Bitcoin Core's
selection is already within a few percent of this one and runs much faster. A MILP
takes a tenth of a second or more per payment; Core's heuristics take far less. This
library pays off where many payments and many UTXOs turn small percentages into real
money, and where a proof of optimality is worth having.

## Results against Bitcoin Core

The [simulator](https://github.com/AntonioVentilii/bitcoin-utxo-lp/blob/main/simulation/README.md) replays a wallet over three years of real fee
rates (December 2023 to December 2026, from mempool.space). At every payment it asks
each algorithm which UTXOs to spend: Bitcoin Core v29's wallet (all of its algorithms,
then the least waste, as Core does), and this library's two models. Every transaction
is built and priced the same way for all of them.

What counts is the fees paid **plus** what the UTXOs left at the end will cost to
spend (at 10 sat/vB, Core's long-term rate): a wallet that saves today by leaving
hundreds of small coins behind pays for them later.

| Scenario (2,000 events each) | Seed | Fees + final UTXOs vs Core: waste model | Fees + final UTXOs vs Core: fee model | UTXOs left (Core / fee / waste) |
| ----------------------------------------- | ---: | -----: | ------: | ---------------: |
| balanced: deposits and payments alike     |    1 | **-1.9%** |  +14.9% |    13 / 474 / 3 |
|                                           |    2 | **-5.6%** |   +5.2% |     6 / 272 / 1 |
|                                           |    3 | **-2.8%** |   +3.6% |     4 / 181 / 3 |
| merchant: many small deposits             |    1 | **-5.5%** |  +38.0% | 201 / 1,127 / 1 |
|                                           |    2 |     +3.0% |  +32.2% |    44 / 483 / 8 |
|                                           |    3 | **-1.7%** |  +31.8% |    75 / 610 / 4 |
| payouts: few large deposits, many payouts |    1 | **-1.7%** |   +1.5% |    42 / 198 / 1 |
|                                           |    2 | **-1.0%** |   +1.7% |    43 / 206 / 1 |
|                                           |    3 | **-1.8%** |   +1.6% |    38 / 186 / 1 |

- **The waste model beats Bitcoin Core's wallet in 8 runs of 9**, by 1% to 5.6%, and
  ends every run with 1 to 8 UTXOs where Core keeps up to 201.
- **The fee model loses all 9.** It minimises each payment's fee on its own, but
  never consolidates and leaves hundreds of small coins behind. Use it for one-off
  payments, not to run a wallet.
- **Where Core still wins.** Merchant seed 2, by 3%. And the comparison values the
  leftover coins at the same 10 sat/vB the waste model plans for: if they are spent at
  4 sat/vB or less, Core wins the merchant scenario on all three seeds, while balanced
  and payouts favour the waste model at any rate from 0 to 60 sat/vB.
- **Every one of the waste model's 9,856 selections was proven optimal** (the fee
  model: 9,848), with a 10 s limit per payment.

Reproduce it with `poetry run python -m simulation.report --seed 1` (a few minutes per
seed).

## Performance

| What                                         | Result                                                                                                |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| One payment in the simulator above           | 0.04 to 0.2 s on average, depending on the run; 19,704 of 19,712 selections proven optimal           |
| 100,000 UTXOs, 5 s limit                     | A 9-input selection in about 7 s (building the model takes the rest); not proven in time, though no cheaper one exists |
| Wallets worth hundreds of bitcoin            | Exact to the sat: checked against brute force on inputs of 1 to 500 BTC                               |

Measured on a laptop with CBC 2.10, the version PuLP ships.

## Recipes

### Pay several recipients at once

```python
from bitcoin_utxo_lp import (
    UTXO,
    BatchCoinSelectionModel,
    BatchSelectionParams,
    Payment,
    SimpleMILPSolver,
)

hot_wallet = [
    UTXO(txid="a" * 64, vout=0, value_sats=1_150_000, input_vbytes=57.5),  # P2TR
    UTXO(txid="b" * 64, vout=1, value_sats=640_000, input_vbytes=67.75),  # P2WPKH
    UTXO(txid="c" * 64, vout=0, value_sats=310_000, input_vbytes=67.75),
]
params = BatchSelectionParams(
    payments=[
        Payment(amount_sats=150_000, output_vbytes=31.0),  # P2WPKH address
        Payment(amount_sats=420_000, output_vbytes=43.0),  # P2TR address
        Payment(amount_sats=75_000, output_vbytes=31.0),
    ],
    fee_rate_sat_per_vb=12.3,
    min_change_sats=546,
    base_overhead_vbytes=10.5,
    change_output_vbytes=31.0,
)
result = SimpleMILPSolver(time_limit_seconds=5).solve(
    BatchCoinSelectionModel(hot_wallet, params)
)
print([u.value_sats for u in result.selected], result.fee_sats, result.change_sats)
```

```
[1150000] 2510 502490
```

The full script is [examples/batch_payments.py](https://github.com/AntonioVentilii/bitcoin-utxo-lp/blob/main/examples/batch_payments.py).

### Consolidate while fees are low

The same wallet and the same 200,000-sat payment, solved by both models:

```python
from bitcoin_utxo_lp import (
    UTXO,
    SelectionParams,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
    TxSizing,
    WasteCoinSelectionModel,
    WasteMILPSolver,
)

wallet = [
    UTXO(txid=c * 64, vout=0, value_sats=v, input_vbytes=68.0)
    for c, v in zip("abcde", [500_000, 120_000, 81_500, 40_000, 12_000])
]
sizing = TxSizing(
    base_overhead_vbytes=10.5,
    recipient_output_vbytes=31.0,
    change_output_vbytes=31.0,
)

for rate in (2.0, 25.0):
    params = SelectionParams(
        target_sats=200_000,
        fee_rate_sat_per_vb=rate,
        min_change_sats=546,
        sizing=sizing,
    )
    fee_result = SimpleMILPSolver().solve(SimpleCoinSelectionModel(wallet, params))
    waste_result = WasteMILPSolver().solve(
        WasteCoinSelectionModel(wallet, params, change_spend_vbytes=68.0)
    )
    for name, r in (("fee", fee_result), ("waste", waste_result)):
        print(rate, name, [u.value_sats for u in r.selected], r.fee_sats)
```

| Fee rate  | Model | Inputs spent (sats)                         | Fee now |
| --------- | ----- | ------------------------------------------- | ------: |
| 2 sat/vB  | fee   | 500,000                                     |     282 |
| 2 sat/vB  | waste | 500,000, 120,000, 81,500, 40,000, 12,000    |     826 |
| 25 sat/vB | fee   | 500,000                                     |   3,525 |
| 25 sat/vB | waste | 500,000                                     |   3,525 |

At 2 sat/vB the waste model pays 544 sats more to sweep in four more coins, coins that
would cost 2,720 sats to spend at 10 sat/vB later. At 25 sat/vB it spends one input,
like the fee model.

### Large wallets and time limits

```python
result = SimpleMILPSolver(time_limit_seconds=5).solve(model)
if not result.is_optimal:
    ...  # valid and funded, but the solver ran out of time before proving it best
```

With a time limit the solver returns the best selection it found. A quick first pass
finds a valid selection fast even on 100,000 UTXOs, and a greedy one is the fallback
when even that pass runs out of time. See
[examples/large_number_of_utxos.py](https://github.com/AntonioVentilii/bitcoin-utxo-lp/blob/main/examples/large_number_of_utxos.py).

### Replay saved cases

```python
from bitcoin_utxo_lp import SimpleCoinSelectionModel, SimpleMILPSolver, load_cases

for case in load_cases("tests/fixtures/cases_v1.json"):
    model = SimpleCoinSelectionModel(utxos=case.utxos, params=case.params)
    ...  # case.expect says "feasible" or "infeasible" when the file records it
```

`load_cases` reads a JSON cases file, like the repository's fixture, into `SavedCase`
objects: the UTXOs, the `SelectionParams` and the expected outcome of each case. It
raises `ValueError` for a file of another format version (`CASES_FORMAT_VERSION`) or a
case off the format, an `expect` other than `"feasible"` or `"infeasible"` included. See
[examples/replay_case.py](https://github.com/AntonioVentilii/bitcoin-utxo-lp/blob/main/examples/replay_case.py).

## Core Concepts

### UTXO

A spendable output with its **fee footprint**, the vbytes it adds as an input:

```python
UTXO(
    txid: str,
    vout: int,
    value_sats: int,
    input_vbytes: float,
)
```

The transaction fee is computed as:

```
tx_vbytes = ceil(base_overhead + recipient_output + change_output + Σ input_vbytes)
fee_sats  = ceil(tx_vbytes × fee_rate_sat_per_vb)
```

### Selection Parameters

```python
SelectionParams(
    target_sats: int,
    fee_rate_sat_per_vb: float,
    min_change_sats: int,
    sizing: TxSizing,
)

TxSizing(
    base_overhead_vbytes: float,
    recipient_output_vbytes: float,
    change_output_vbytes: float,
)
```

Together with the UTXOs, these parameters fully define the optimisation problem.

### Batch Parameters

To pay several recipients in one transaction, each recipient is a `Payment`:

```python
Payment(
    amount_sats: int,
    output_vbytes: float,
)

BatchSelectionParams(
    payments: Sequence[Payment],
    fee_rate_sat_per_vb: float,
    min_change_sats: int,
    base_overhead_vbytes: float,
    change_output_vbytes: float,
)
```

The transaction then has every payment output and one change output:

```
tx_vbytes = ceil(base_overhead + Σ output_vbytes + change_output + Σ input_vbytes)
fee_sats  = ceil(tx_vbytes × fee_rate_sat_per_vb)
```

## Optimisation Models

### SimpleCoinSelectionModel

Minimises the fee of one payment. Encodes the selection as a mixed-integer program:

* Binary variable per UTXO (`x_i ∈ {0,1}`)
* Integer variables for the transaction vbytes and the fee, so the model optimises
  the same rounded figures the result reports
* Constraints:

    * selected_value = target + change + fee
    * change ≥ min_change (a change output is always created)
    * the balance is written in two digits of base B (about the square root of the
      largest amount), joined by an integer carry, so it stays exact to the sat on
      wallets worth hundreds of bitcoin
* Objective:

    * minimise the fee, then the vbytes among equal fees

The model is built with PuLP and does not depend on a specific solver.

### BatchCoinSelectionModel

Pays several recipients in one transaction, with one change output:

```python
model = BatchCoinSelectionModel(utxos, batch_params)
solution = SimpleMILPSolver().solve(model)
```

The size and the balance of the transaction see the payments only through their
totals, so the batch is solved as `SimpleCoinSelectionModel` paying the sum of the
amounts through outputs of the summed size (`as_single_payment()`). It has the same
guarantees: integer vbytes and fee rounded up, change at least `min_change_sats`, the
seed pass, `ValueError` for invalid parameters (no payments, or an amount that is not
positive).

One batch pays the overhead and the change output once instead of once per payment,
and often needs fewer inputs: on the five-withdrawal case in
`tests/test_batch_model.py`, at 12.3 sat/vB, the batch costs 3,555 sats against
8,562 for five separate transactions.

### WasteCoinSelectionModel

Minimises Bitcoin Core's waste metric instead of today's fee, and may leave out the
change output:

```python
model = WasteCoinSelectionModel(
    utxos,
    params,
    change_spend_vbytes=68.0,            # the input that will spend the change
    long_term_fee_rate_sat_per_vb=10.0,  # default, Core's -consolidatefeerate
    discard_fee_rate_sat_per_vb=3.0,     # default, Core's discard rate floor
)
solution = WasteMILPSolver().solve(model)
```

```
waste          = Σ over inputs (fee now − fee at the long-term rate)
                 + cost of change   with a change output
                 + excess           without one
cost of change = change output fee now + spending it at the discard rate
excess         = Σ (value − fee now) of the inputs − target − fee of overhead and recipient
```

Each input's fees are rounded up on their own, as Bitcoin Core does. The default rates are exported as
`DEFAULT_LONG_TERM_FEE_RATE_SAT_PER_VB` and `DEFAULT_DISCARD_FEE_RATE_SAT_PER_VB`.

* Two problems, one without a change output (`build_changeless`) and one with it
  (`build_with_change`), and the lesser waste wins. Without it the excess must lie
  between 0 and the cost of change, Bitcoin Core's Branch and Bound window, and goes to
  the miners: `change_sats` is 0 and `fee_sats` is everything above the target
* With it, the change is at least `min_change_sats`
* Below the long-term rate an input costs less now than later, so the model
  consolidates; above it, it spends as few inputs as it can
* Integer vbytes and fees rounded up, as in `SimpleCoinSelectionModel`
* `model.evaluate(selected)` returns the transaction a selection makes as a
  `WasteEvaluation`: change, excess, fee, vbytes and the waste in whole sats

`SimpleCoinSelectionModel` minimises the fee of one payment and always creates change,
so it never consolidates: over a long run of payments it leaves the wallet more UTXOs
to spend later. Use this model when the wallet's whole life matters, not one payment.

### Solvers

#### SimpleMILPSolver

* Solves `SimpleCoinSelectionModel` or `BatchCoinSelectionModel` with CBC, seeded by a
  quick first pass (`build_seed`) that finds a valid selection fast even on very large
  UTXO sets
* Raises `RuntimeError` when no selection can fund the target
* With `time_limit_seconds`, returns the best selection found when time runs out;
  `is_optimal` tells whether the solver proved it optimal. The limit is shared by both passes;
  building the models for very large UTXO sets takes extra time on top. When CBC finds no
  selection at all in time, a greedy one (`greedy_seed`: most effective value per vbyte
  first) is returned instead, valid but not minimal. The greedy one keeps the seed pass's
  margin for rounding (up to the fee rate plus 1 sat), so when no selection clears that
  margin the solve still raises `RuntimeError`, even if the exact model has a selection

#### WasteMILPSolver

* Solves `WasteCoinSelectionModel` the same way, with the same time limit, seed pass and
  `is_optimal`; the result is the least-waste transaction the selection funds
* Runs the changeless problem and the one with change, and keeps the lesser waste; ties
  go to the transaction without change. `is_optimal` needs both proven: optimal, or
  without any selection

## Solution Object

The solver returns a structured result:

```python
solution.selected           # tuple of chosen UTXOs
solution.total_input_sats
solution.total_output_sats  # payments + change
solution.fee_sats
solution.change_sats        # 0 when WasteMILPSolver leaves out the change output
solution.tx_vbytes
solution.is_optimal         # False if a time limit stopped the search early
```

## Guarantees and tests

- **Optimality is checked against brute force.** `tests/test_optimality_exhaustive.py`
  and `tests/test_optimality_exhaustive_waste.py` try every subset of small wallets, at
  whole and fractional fee rates, and of wallets with inputs of 1 to 500 BTC, and check
  that each model finds the best one there is: the least fee for the fee and batch
  models, the least waste for the waste model. They also keep the cases where CBC once
  returned a wrong answer.
- **Invariants on random inputs.** Property-based tests (Hypothesis) and a saved set of
  generated cases (`tests/fixtures/cases_v1.json`) check that every selection balances
  to the sat (inputs = payment + fee + change), keeps the change at least
  `min_change_sats`, and reports the fee its rounded vbytes call for.
- **Strictly typed.** `mypy --strict` over the whole repository. PuLP ships without
  type stubs, so only `pulp` is exempt.
- **No transactions.** The library does not build, sign or broadcast anything: it only
  answers which UTXOs to spend.

## Development

```bash
git clone https://github.com/AntonioVentilii/bitcoin-utxo-lp.git
cd bitcoin-utxo-lp
poetry install
poetry run pytest
```

`make format`, `make lint`, `make typecheck` and `make gate` run the same gates as CI
(`make gate` checks complexity, duplicates and file length). More examples are in [examples/](https://github.com/AntonioVentilii/bitcoin-utxo-lp/blob/main/examples/README.md).

## License

[Business Source License 1.1](https://github.com/AntonioVentilii/bitcoin-utxo-lp/blob/main/LICENSE), not an open-source licence:

- **Free:** any non-production use (trying it, testing, evaluating, studying it), and
  production use for personal, non-commercial purposes and academic or non-profit
  research.
- **Commercial licence needed:** production use by or for a business (an exchange, a
  custodian, a wallet, a payment processor). Ask through
  [github.com/AntonioVentilii](https://github.com/AntonioVentilii).
- **Open later:** each version becomes Apache 2.0 (or GPL v2.0 or later) four years
  after its release.

`simulation/coinselection/`, the port of Bitcoin Core's algorithms, stays under
Bitcoin Core's MIT licence.
