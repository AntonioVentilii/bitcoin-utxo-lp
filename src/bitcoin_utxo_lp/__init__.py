from importlib.metadata import PackageNotFoundError, version

from .cases import CASES_FORMAT_VERSION, load_cases
from .model import BatchCoinSelectionModel, SimpleCoinSelectionModel
from .solver import SimpleMILPSolver, WasteMILPSolver
from .types import (
    UTXO,
    BatchSelectionParams,
    CaseOutcome,
    Payment,
    SavedCase,
    SelectionParams,
    SelectionResult,
    TxSizing,
    WasteEvaluation,
)
from .waste_model import (
    DEFAULT_DISCARD_FEE_RATE_SAT_PER_VB,
    DEFAULT_LONG_TERM_FEE_RATE_SAT_PER_VB,
    WasteCoinSelectionModel,
)

try:
    __version__ = version("bitcoin-utxo-lp")
except PackageNotFoundError:  # pragma: no cover
    __version__ = "0.2.1"


__all__ = [
    "UTXO",
    "TxSizing",
    "SelectionParams",
    "Payment",
    "BatchSelectionParams",
    "SelectionResult",
    "WasteEvaluation",
    "SavedCase",
    "CaseOutcome",
    "SimpleCoinSelectionModel",
    "BatchCoinSelectionModel",
    "WasteCoinSelectionModel",
    "SimpleMILPSolver",
    "WasteMILPSolver",
    "DEFAULT_LONG_TERM_FEE_RATE_SAT_PER_VB",
    "DEFAULT_DISCARD_FEE_RATE_SAT_PER_VB",
    "load_cases",
    "CASES_FORMAT_VERSION",
]
