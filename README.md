# bitcoin-utxo-lp

A **Bitcoin UTXO coin-selection engine** built around a **Mixed-Integer Linear Programming (MILP)** model.

This library focuses on **optimal, explainable, and testable** UTXO selection under realistic Bitcoin constraints: fees,
dust, change outputs, and input sizes.

___

## Table of Contents

- [Features](#-features)
- [Installation](#-installation)
- [Quick Example](#-quick-example)
- [Core Concepts](#-core-concepts)
    - [UTXO](#utxo)
    - [Selection Parameters](#selection-parameters)
    - [Batch Parameters](#batch-parameters)
- [Optimisation Models](#-optimisation-models)
    - [SimpleCoinSelectionModel](#simplecoinselectionmodel)
    - [BatchCoinSelectionModel](#batchcoinselectionmodel)
    - [WasteCoinSelectionModel](#wastecoinselectionmodel)
    - [Solvers](#solvers)
- [Solution Object](#-solution-object)
- [Testing Philosophy](#-testing-philosophy)
- [Type Checking](#️-type-checking)
- [Safety & Correctness](#-safety--correctness)
- [License](#-license)

---

## ✨ Features

* 🔢 **MILP coin selection model**, solved with CBC through PuLP
* ⚖️ Minimises the transaction fee, or Bitcoin Core's waste metric over the wallet's life
* 📦 Pays one recipient or a batch of recipients in one transaction
* 📏 Fees reported in whole **vbytes** and whole sats, rounded up as wallets do
* 🔄 Deterministic and reproducible solutions
* 🧪 Covered by exhaustive, scenario and property-based tests

## 📦 Installation

Using **Poetry** (recommended):

```bash
poetry add bitcoin-utxo-lp
```

Or for development:

```bash
git clone https://github.com/AntonioVentilii/bitcoin-utxo-lp.git
cd bitcoin-utxo-lp
poetry install
```

## 🚀 Quick Example

```python
from bitcoin_utxo_lp import (
    UTXO,
    SelectionParams,
    SimpleCoinSelectionModel,
    SimpleMILPSolver,
    TxSizing,
)

utxos = [
    UTXO(
        txid="a" * 64,
        vout=0,
        value_sats=1_000,
        input_vbytes=68.0,
    ),
]

params = SelectionParams(
    target_sats=300,
    fee_rate_sat_per_vb=1.0,
    min_change_sats=1,
    sizing=TxSizing(
        base_overhead_vbytes=10.0,
        recipient_output_vbytes=31.0,
        change_output_vbytes=31.0,
    ),
)

model = SimpleCoinSelectionModel(utxos, params)
solver = SimpleMILPSolver()

solution = solver.solve(model)

print(solution.selected)
print(solution.fee_sats)
print(solution.change_sats)
```

## 🧠 Core Concepts

### UTXO

A spendable output with an associated **fee footprint**:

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

## 🧮 Optimisation Models

### SimpleCoinSelectionModel

Encodes the selection problem as a mixed-integer program:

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
`simulation/` compares both with Bitcoin Core's wallet over three years of fee rates.

### Solvers

#### SimpleMILPSolver

* Solves either model with CBC, seeded by a quick first pass (`build_seed`) that finds a
  valid selection fast even on very large UTXO sets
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

## 📤 Solution Object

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

This makes it easy to:

* inspect decisions
* debug constraints
* export metrics

## 🧪 Testing Philosophy

The project is designed for **test-first optimisation**.

Recommended test categories:

### Deterministic Scenarios

* single UTXO exact match
* exact target + fee
* forced change creation
* dust rejection

### Edge Cases

* insufficient funds
* fee > UTXO value
* zero-change solutions
* large fee rates

### Property-Based Tests

* monotonicity w.r.t fee rate
* solution validity invariants
* no negative change
* no overspending

## ⚙️ Type Checking

This project is **fully typed** and designed to work with `mypy`.

PuLP ships without type stubs, so `pyproject.toml` sets `ignore_missing_imports` for
`pulp` only. Strict typing applies everywhere else.

## 🔐 Safety & Correctness

This library **does not construct transactions** and **does not sign anything**.

It only solves the **selection problem**.
Transaction construction, signing, and broadcast must be handled separately.

## 📜 License

TBD
