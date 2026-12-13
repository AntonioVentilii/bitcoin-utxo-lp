from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .types import UTXO, SavedCase, SelectionParams, TxSizing

CASES_FORMAT_VERSION = 1


def load_cases(path: str | Path) -> list[SavedCase]:
    """
    The cases saved in a JSON cases file, in file order.

    The file stores only each UTXO's value and size, so a UTXO gets the txid
    and vout of its position in its case.
    """
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    version = payload.get("version")
    if version != CASES_FORMAT_VERSION:
        raise ValueError(f"unsupported cases format version: {version!r}")
    return [_saved_case(case) for case in payload["cases"]]


def _saved_case(case: dict[str, Any]) -> SavedCase:
    # The generator writes sizes and fee rates as strings to keep the JSON stable,
    # so every number goes through int() or float().
    sizing = TxSizing(
        base_overhead_vbytes=float(case["base_overhead_vbytes"]),
        recipient_output_vbytes=float(case["recipient_output_vbytes"]),
        change_output_vbytes=float(case["change_output_vbytes"]),
    )
    params = SelectionParams(
        target_sats=int(case["target_sats"]),
        fee_rate_sat_per_vb=float(case["fee_rate_sat_per_vb"]),
        min_change_sats=int(case["min_change_sats"]),
        sizing=sizing,
    )
    utxos = tuple(
        UTXO(
            txid=f"{i:064x}",
            vout=i,
            value_sats=int(u["value_sats"]),
            input_vbytes=float(u["input_vbytes"]),
        )
        for i, u in enumerate(case["utxos"])
    )
    return SavedCase(utxos=utxos, params=params, expect=case.get("expect"))
