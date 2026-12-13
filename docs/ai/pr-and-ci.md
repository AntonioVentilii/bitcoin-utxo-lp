# Pull requests and CI

One purpose per pull request, each branched from `main` and mergeable in any order:
[rules 2 and 3](./code-standard.md)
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
and test") runs the same in check-only mode. The check `main` requires is `checks-pass`:
it waits on every other job of `ci.yml` and fails unless all of them succeeded
(`.github/actions/needs_success`). A new job in `ci.yml` joins its `needs`, or `main`
merges without it.

```bash
poetry check --lock
poetry run black --check .
poetry run ruff format --check .
poetry run toml-sort --check pyproject.toml
poetry run ruff check --no-fix .
poetry run mypy .
poetry run pytest
make gate
```

`make format` and `make lint` apply the fixes. The ruleset on `main` also requires
GitGuardian, no CodeQL alert of high severity or above, and resolved threads.

## The quality gate

`make gate` checks the shape of the code against the code standard, at the level of the
code when it was added: it passes today and only gets stricter. CI runs it as the last
step of "Lint, typecheck and test".

- **ruff** (`[tool.ruff.lint]` in `pyproject.toml`): likely bugs (B); per function at
  most complexity 10, 10 branches, 5 returns, 30 statements, 5 arguments and 3 levels
  of nesting; no positional boolean flags (FBT001, FBT002); `| None` on a parameter
  that defaults to None (RUF013); no commented-out code (ERA001); no stale `noqa`
  (RUF100).
- **The ruff baseline**: `[tool.ruff.lint.per-file-ignores]` lists, for each file, the
  rules it broke when the gate came in. A new file gets every rule.
  `.github/scripts/check_ruff_baseline.py` fails when an entry is no longer needed, so
  the pull request that clears a rule in a file removes its entry.
- **Duplicates**: jscpd (`.jscpd.json`) allows at most the share of duplicated Python
  lines set in `threshold`.
- **File length**: at most 300 lines per tracked Python file
  (`.github/scripts/check-file-length.sh`). A file that was longer has its own cap,
  its length then; the script fails when the file is shorter than its cap or within
  300 lines, so the pull request that shortens it lowers or removes the cap.

Never raise a limit, add a baseline entry or add a code to one to get to green: change
the code instead.

What the gate does not prevent on its own:

- A baseline entry silences every violation of its rule in that file, new ones too. A
  reviewer checks that a file in the baseline does not take a new one.
- The jscpd threshold and ruff's per-function limits are lowered by hand: the pull
  request that brings the duplicates down lowers `threshold` to the new value.
