from importlib.metadata import PackageNotFoundError, version

from .model import BatchCoinSelectionModel, SimpleCoinSelectionModel
from .solver import SimpleMILPSolver
from .types import (
    UTXO,
    BatchSelectionParams,
    Payment,
    SelectionParams,
    SelectionResult,
    TxSizing,
)

try:
    __version__ = version("bitcoin-utxo-lp")
except PackageNotFoundError:  # pragma: no cover
    __version__ = "0.0.0"


__all__ = [
    "UTXO",
    "TxSizing",
    "SelectionParams",
    "Payment",
    "BatchSelectionParams",
    "SelectionResult",
    "SimpleCoinSelectionModel",
    "BatchCoinSelectionModel",
    "SimpleMILPSolver",
]
