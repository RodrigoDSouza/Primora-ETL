"""Postal integration; disabled by default and explicitly bounded per execution."""

from .clients import Address, Attempt, BrasilAPIClient, ViaCEPClient
from .lookup import CepLookup, CepPolicy, LookupResult

__all__ = [
    "Address",
    "Attempt",
    "BrasilAPIClient",
    "ViaCEPClient",
    "CepLookup",
    "CepPolicy",
    "LookupResult",
]
