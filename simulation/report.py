"""
Runs every algorithm on every scenario and prints the results as markdown.

    poetry run python -m simulation.report [--events N] [--seed S]
        [--milp-time-limit SECONDS] [--scenario NAME ...]
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from simulation.coinselection.groups import DEFAULT_CONSOLIDATE_FEERATE
from simulation.feerates import load_feerates
from simulation.scenarios import SCENARIOS, Scenario, generate_scenario
from simulation.selectors import selectors
from simulation.simulator import SimulationResult, simulate

DEFAULT_EVENTS = 2000
DEFAULT_SEED = 1
DEFAULT_MILP_TIME_LIMIT_SECONDS = 10

_HEADER = (
    "| Algorithm | Total fees (sats) | Mean fee / payment | Mean inputs "
    "| Changeless | Final UTXOs "
    f"| Fees + spending the final UTXOs at {DEFAULT_CONSOLIDATE_FEERATE / 1000:g} "
    "sat/vB | Selection time (s) | Proven optimal | Failed |"
)
_RULE = "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"


def _row(result: SimulationResult) -> str:
    paid = len(result.payments)
    changeless_share = result.changeless / paid if paid else 0.0
    proven = f"{result.proven_optimal}/{paid}" if result.can_prove else "n/a"
    cells = (
        result.selector,
        f"{result.total_fees:,}",
        f"{result.mean_fee:,.0f}",
        f"{result.mean_inputs:.2f}",
        f"{changeless_share:.1%}",
        f"{len(result.final_utxos):,}",
        f"{result.total_fees + result.leftover_cost:,}",
        f"{result.seconds:.1f}",
        proven,
        str(result.failures),
    )
    return "| " + " | ".join(cells) + " |"


def scenario_table(scenario: Scenario, results: Sequence[SimulationResult]) -> str:
    spec = scenario.spec
    lines = [
        f"### {spec.name}: {spec.description}",
        "",
        f"{len(scenario.steps)} events, {scenario.payments} payments, seed "
        f"{scenario.seed}. Deposits {spec.deposit_share:.0%} of events, median "
        f"deposit {spec.deposit_median_sats:,} sats, median payment "
        f"{spec.payment_median_sats:,} sats.",
        "",
        _HEADER,
        _RULE,
        *(_row(r) for r in results),
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=DEFAULT_EVENTS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--milp-time-limit", type=int, default=DEFAULT_MILP_TIME_LIMIT_SECONDS
    )
    parser.add_argument(
        "--scenario",
        action="append",
        choices=[s.name for s in SCENARIOS],
        help="run only these scenarios (default: all)",
    )
    args = parser.parse_args(argv)

    feerates = load_feerates()
    specs = [s for s in SCENARIOS if not args.scenario or s.name in args.scenario]
    for spec in specs:
        scenario = generate_scenario(spec, feerates, args.events, args.seed)
        results = []
        for selector in selectors(args.milp_time_limit):
            print(f"{spec.name}: {selector.name}", file=sys.stderr, flush=True)
            results.append(simulate(scenario, selector))
        print(scenario_table(scenario, results))
        print(flush=True)


if __name__ == "__main__":
    main()
