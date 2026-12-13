from __future__ import annotations

import json
from pathlib import Path
from typing import get_args

from .types import UTXO, CaseOutcome, SavedCase, SelectionParams, TxSizing

CASES_FORMAT_VERSION = 1


def load_cases(path: str | Path) -> list[SavedCase]:
    """
    The cases saved in a JSON cases file, in file order.

    The file stores only each UTXO's value and size, so a UTXO gets the txid
    and vout of its position in its case. Raises ValueError for a file of
    another format version or one that does not follow the format.
    """
    payload = _object(json.loads(Path(path).read_text(encoding="utf-8")), "the file")
    version = payload.get("version")
    if version != CASES_FORMAT_VERSION:
        raise ValueError(f"unsupported cases format version: {version!r}")
    return [
        _saved_case(_object(case, f"case {i}"))
        for i, case in enumerate(_list(payload, "cases"))
    ]


def _saved_case(case: dict[str, object]) -> SavedCase:
    sizing = TxSizing(
        base_overhead_vbytes=float(_number(case, "base_overhead_vbytes")),
        recipient_output_vbytes=float(_number(case, "recipient_output_vbytes")),
        change_output_vbytes=float(_number(case, "change_output_vbytes")),
    )
    params = SelectionParams(
        target_sats=int(_number(case, "target_sats")),
        fee_rate_sat_per_vb=float(_number(case, "fee_rate_sat_per_vb")),
        min_change_sats=int(_number(case, "min_change_sats")),
        sizing=sizing,
    )
    utxos = []
    for i, item in enumerate(_list(case, "utxos")):
        utxo = _object(item, f"UTXO {i}")
        utxos.append(
            UTXO(
                txid=f"{i:064x}",
                vout=i,
                value_sats=int(_number(utxo, "value_sats")),
                input_vbytes=float(_number(utxo, "input_vbytes")),
            )
        )
    return SavedCase(utxos=tuple(utxos), params=params, expect=_outcome(case))


def _object(value: object, what: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{what} is not a JSON object")
    return {str(key): item for key, item in value.items()}


def _list(obj: dict[str, object], key: str) -> list[object]:
    value = obj.get(key)
    if not isinstance(value, list):
        raise ValueError(f"{key!r} is not a JSON list")
    return list(value)


def _number(obj: dict[str, object], key: str) -> int | float | str:
    # The generator writes sizes and fee rates as strings to keep the JSON stable.
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise ValueError(f"{key!r} is not a number: {value!r}")
    return value


def _outcome(case: dict[str, object]) -> CaseOutcome | None:
    expect = case.get("expect")
    if expect is None:
        return None
    if expect == "feasible":
        return "feasible"
    if expect == "infeasible":
        return "infeasible"
    raise ValueError(f"'expect' is not one of {get_args(CaseOutcome)}: {expect!r}")
