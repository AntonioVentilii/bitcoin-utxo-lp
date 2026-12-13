from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from bitcoin_utxo_lp import CASES_FORMAT_VERSION

SCRIPT_DIR = Path(__file__).resolve().parent
TESTS_DIR = SCRIPT_DIR.parent
FIXTURES_DIR = TESTS_DIR / "fixtures"
DEFAULT_OUT = FIXTURES_DIR / "cases_v1.json"

InputVBytes = Literal["58", "68", "91", "148"]


@dataclass(frozen=True, slots=True)
class UTXOCase:
    value_sats: int
    input_vbytes: str  # stored as string for JSON stability


@dataclass(frozen=True, slots=True)
class CaseV1:
    expect: Literal["feasible", "infeasible"]
    target_sats: int
    fee_rate_sat_per_vb: str
    min_change_sats: int
    base_overhead_vbytes: str
    recipient_output_vbytes: str
    change_output_vbytes: str
    utxos: list[UTXOCase]


# v1 sizing, stored with every case.
BASE_VBYTES = 10.0
RECIPIENT_OUTPUT_VBYTES = 31.0
CHANGE_OUTPUT_VBYTES = 31.0
INPUT_VBYTES_CHOICES: list[InputVBytes] = ["58", "68", "91", "148"]
MAX_INPUT_VBYTES = 148.0


def _fee_upper_bound_sat(fee_rate: float, utxo_count: int) -> int:
    # Upper bound fee: worst-case assume spending all utxos and large inputs.
    vbytes = (
        BASE_VBYTES
        + RECIPIENT_OUTPUT_VBYTES
        + CHANGE_OUTPUT_VBYTES
        + (MAX_INPUT_VBYTES * float(utxo_count))
    )
    return int((fee_rate * vbytes) + 0.999999999)  # ceil-ish safe bound


def _random_utxos(rnd: random.Random, count: int) -> list[UTXOCase]:
    utxos: list[UTXOCase] = []
    for _ in range(count):
        vb = rnd.choice(INPUT_VBYTES_CHOICES)
        # A few larger UTXOs
        if rnd.random() < 0.8:
            value = rnd.randint(300, 50_000)
        else:
            value = rnd.randint(50_000, 250_000)
        utxos.append(UTXOCase(value_sats=value, input_vbytes=vb))
    return utxos


def _random_case(rnd: random.Random, infeasible_ratio: float) -> CaseV1:
    fee_rate = float(rnd.choice([1, 2, 3, 5, 8, 10]))
    min_change = int(rnd.choice([1, 100, 300, 546]))

    utxo_count = rnd.randint(5, 25)
    target = rnd.randint(2_000, 200_000)

    utxos = _random_utxos(rnd, utxo_count)

    total = sum(u.value_sats for u in utxos)
    fee_ub = _fee_upper_bound_sat(fee_rate, len(utxos))

    required_for_simple = target + min_change + fee_ub

    make_infeasible = rnd.random() < infeasible_ratio

    expect: Literal["feasible", "infeasible"]

    if make_infeasible:
        # Force infeasible by setting target beyond any possible sum, or by
        # setting a too-high min_change relative to total.
        if rnd.random() < 0.5:
            # Target too high
            target = total + rnd.randint(1_000, 50_000)
        else:
            # Make min_change impossible (even if target were met)
            # Increase min_change to exceed any leftover.
            min_change = max(min_change, total + 1)
        expect = "infeasible"
    else:
        # Ensure feasible by topping up with one big UTXO if needed.
        if total < required_for_simple:
            deficit = required_for_simple - total
            utxos.append(
                UTXOCase(
                    value_sats=deficit + rnd.randint(0, 10_000),
                    input_vbytes="68",
                )
            )
        expect = "feasible"

    return CaseV1(
        expect=expect,
        target_sats=int(target),
        fee_rate_sat_per_vb=str(fee_rate),
        min_change_sats=int(min_change),
        base_overhead_vbytes=str(BASE_VBYTES),
        recipient_output_vbytes=str(RECIPIENT_OUTPUT_VBYTES),
        change_output_vbytes=str(CHANGE_OUTPUT_VBYTES),
        utxos=utxos,
    )


def generate_cases(
    *,
    seed: int = 1337,
    n_cases: int = 30,
    infeasible_ratio: float = 0.2,
) -> list[CaseV1]:
    rnd = random.Random(seed)
    return [_random_case(rnd, infeasible_ratio) for _ in range(n_cases)]


def save_cases(cases: list[CaseV1], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": CASES_FORMAT_VERSION, "cases": [asdict(c) for c in cases]}
    out_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def main() -> None:
    cases = generate_cases(seed=1337, n_cases=30, infeasible_ratio=0.2)
    save_cases(cases, DEFAULT_OUT)
    print(f"Wrote {len(cases)} cases to: {DEFAULT_OUT}")


if __name__ == "__main__":
    main()
