"""Structural readers: preserve inputs without applying ETL business rules."""

from .base import (
    REQUIRED_COLUMNS,
    ImportValidationError,
    ReadResult,
    SheetSelectionRequired,
)
from .dispatch import inspect_file

__all__ = [
    "REQUIRED_COLUMNS",
    "ImportValidationError",
    "ReadResult",
    "SheetSelectionRequired",
    "inspect_file",
]
