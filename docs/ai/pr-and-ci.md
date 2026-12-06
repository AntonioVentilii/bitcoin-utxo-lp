# Pull requests and CI

One purpose per pull request, each branched from `main` and mergeable in any order:
[rules 2 and 3](https://github.com/AntonioVentilii/officina/blob/main/standards/code.md)
of the code standard.

- **Branch**: `av/<short-purpose>`.
- **Title**: a conventional commit naming the purpose in one imperative sentence, for
  example "fix: solve fractional fee rates exactly". It becomes the squashed commit and
  the changelog entry ([release workflow](./workflows/release.md)); the "Conventional PR
  title" check enforces it.
- **Body**: Why, What, Tests. Say what you measured when behaviour or speed changes.
- **Merge**: squash only, by the owner; nothing merges by itself.

## Local gates

Run before opening a pull request; CI (`.github/workflows/ci.yml`, job "Lint, typecheck
and test") runs the same in check-only mode and is required on `main`:

```bash
poetry check --lock
poetry run black --check .
poetry run ruff format --check .
poetry run toml-sort --check pyproject.toml
poetry run ruff check --no-fix .
poetry run mypy .
poetry run pytest
```

`make format` and `make lint` apply the fixes. The ruleset on `main` also requires
GitGuardian, no CodeQL alert of high severity or above, and resolved threads.
