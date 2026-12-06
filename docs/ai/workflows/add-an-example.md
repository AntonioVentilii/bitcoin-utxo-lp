# Add an example

1. Add `examples/<scenario>.py` with a `main()` and the `if __name__ == "__main__"` guard,
   like `examples/simple_coin_selection.py`. Import only from `bitcoin_utxo_lp`.
2. Print the selection, the fee, the change and the solve time.
3. Run it, then add a line for it to `examples/README.md`.

`examples/try_it.ipynb` is the notebook behind the README's "Open in Colab" badge. It
installs the library from PyPI, so it may use only what the latest release exports. When a
release changes the public API, run its code cells against that release and keep its
README entry in `examples/README.md` true. `ruff check` and `ruff format` cover it.
