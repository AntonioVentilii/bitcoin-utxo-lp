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
- [Optimisation Models](#-optimisation-models)
    - [SimpleCoinSelectionModel](#simplecoinselectionmodel)
    - [Solvers](#solvers)
- [Solution Object](#-solution-object)
- [Testing Philosophy](#-testing-philosophy)
- [Type Checking](#️-type-checking)
- [Safety & Correctness](#-safety--correctness)
- [License](#-license)

---

## ✨ Features

* 🔢 **MILP coin selection model**, solved with CBC through PuLP
* ⚖️ Minimises the transaction fee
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

## 🧮 Optimisation Models

### SimpleCoinSelectionModel

Encodes the selection problem as a mixed-integer program:

* Binary variable per UTXO (`x_i ∈ {0,1}`)
* Integer variables for the change, the transaction vbytes and the fee, so the
  model optimises the same rounded figures the result reports
* Constraints:

    * selected_value = target + change + fee
    * change ≥ min_change (a change output is always created)
* Objective:

    * minimise the fee, then the vbytes among equal fees

The model is built with PuLP and does not depend on a specific solver.

### Solvers

#### SimpleMILPSolver

* Solves the model with CBC, seeded by a quick first pass (`build_seed`) that finds a
  valid selection fast even on very large UTXO sets
* Raises `RuntimeError` when no selection can fund the target
* With `time_limit_seconds`, returns the best selection found when time runs out;
  `is_optimal` tells whether the solver proved it optimal. The limit is shared by both passes;
  building the models for very large UTXO sets takes extra time on top

## 📤 Solution Object

The solver returns a structured result:

```python
solution.selected           # tuple of chosen UTXOs
solution.total_input_sats
solution.total_output_sats  # recipient + change
solution.fee_sats
solution.change_sats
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
