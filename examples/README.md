# Examples

## simple_coin_selection.py

Minimal end-to-end example showing:
- defining UTXOs
- setting transaction parameters
- solving coin selection via MILP

Run with:

```bash
python examples/simple_coin_selection.py
```

## batch_payments.py

Pays four recipients in one transaction with `BatchCoinSelectionModel`: one shared
overhead, one change output and the inputs that minimise the rounded fee.

Run with:

```bash
python examples/batch_payments.py
```

## try_it.ipynb

A notebook for Google Colab: installs the library from PyPI, then lets you edit a wallet
and a payment, compares the fee and waste models at a low and a high fee rate, and pays
three recipients in one transaction.

Open it with the "Open in Colab" badge in the README, or locally with Jupyter.
