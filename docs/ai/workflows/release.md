# Release a version

Releases are made by [release-please](https://github.com/googleapis/release-please).
Nobody edits the version or the changelog by hand.

1. Every pull request title is a conventional commit (`feat: …`, `fix: …`, `docs: …`;
   the types are in `release-please-config.json`). The squash merge makes it the
   commit message on `main`, and `.github/workflows/pr-title.yml` checks it.
2. On every push to `main`, `.github/workflows/release-please.yml` opens or updates a
   pull request titled `chore(release): vX.Y.Z`. It sets `version` in `pyproject.toml`,
   updates `.release-please-manifest.json` and writes `CHANGELOG.md` from the commits.
   Below 1.0, a `feat` bumps the patch and a breaking change (`feat!: …`) the minor.
3. The owner merges that pull request when the release should go out. release-please
   then tags `main` `vX.Y.Z` and creates the GitHub release.
4. The tag starts `.github/workflows/publish.yml`, which builds and publishes to PyPI
   through the `pypi` environment. Check https://pypi.org/p/bitcoin-utxo-lp shows the
   new version.

release-please runs with the token of the owner's av-automation GitHub App, which must
be installed on this repository: `RELEASE_BOT_APP_ID` variable (`4365677`, passed to
`actions/create-github-app-token` as `client-id`, which takes the App ID too) and
`RELEASE_BOT_PRIVATE_KEY` secret (the App's private key, the one the owner's other
repositories use): a tag pushed with
the workflow's own `GITHUB_TOKEN` would not start `publish.yml`.
