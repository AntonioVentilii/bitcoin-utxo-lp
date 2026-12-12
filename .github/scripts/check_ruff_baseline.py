"""The ruff baseline in pyproject.toml only shrinks: once a file is clean of a rule,
its entry goes, so the rule holds there."""

import json
import subprocess
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    baseline: dict[str, list[str]] = config["tool"]["ruff"]["lint"].get(
        "per-file-ignores", {}
    )
    run = subprocess.run(
        [
            "ruff",
            "check",
            "--no-fix",
            "--config",
            "lint.per-file-ignores = {}",
            "--output-format",
            "json",
            "--exit-zero",
            ".",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    found: defaultdict[str, set[str]] = defaultdict(set)
    for violation in json.loads(run.stdout):
        path = Path(violation["filename"]).resolve().relative_to(ROOT).as_posix()
        found[path].add(violation["code"])
    stale = [
        f"{path}: {code}"
        for path, codes in sorted(baseline.items())
        for code in codes
        if code not in found[path]
    ]
    if stale:
        print(
            "pyproject.toml lists rules these files no longer break."
            " Remove them from [tool.ruff.lint.per-file-ignores]:"
        )
        print("\n".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
