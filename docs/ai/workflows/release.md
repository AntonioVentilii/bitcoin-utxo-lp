# Release a version

Ask the owner first: a release publishes to PyPI.

1. In a pull request of its own, set `version` in `pyproject.toml` (semantic versioning;
   a new result field is a minor version while below 1.0).
2. After it is merged, tag `main`: `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. `.github/workflows/publish.yml` builds and publishes to PyPI through the `pypi`
   environment. Check https://pypi.org/p/bitcoin-utxo-lp shows the new version.
