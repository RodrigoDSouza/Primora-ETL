"""Bounded, execution-scoped postal lookup, independent from pandas and ORM."""

import math
import time
from dataclasses import dataclass

from .clients import BrasilAPIClient, ViaCEPClient, addresses_diverge, valid_cep


@dataclass(frozen=True)
class CepPolicy:
    enabled: bool = False
    timeout: float = 3
    max_ceps: int = 5
    max_requests: int = 10
    budget_seconds: float = 30
    interval_seconds: float = 1
    verify_secondary: bool = False

    def __post_init__(self):
        if not isinstance(self.enabled, bool) or not isinstance(self.verify_secondary, bool):
            raise ValueError("Habilitação e conferência secundária precisam ser booleanas.")
        for name, maximum in (("max_ceps", 50), ("max_requests", 100)):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= maximum:
                raise ValueError(f"{name} precisa ser inteiro entre 1 e {maximum}.")
        for name, maximum in (("timeout", 10), ("budget_seconds", 120)):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0 < value <= maximum
            ):
                raise ValueError(f"{name} precisa ser positivo e no máximo {maximum}.")
        if (
            isinstance(self.interval_seconds, bool)
            or not isinstance(self.interval_seconds, (int, float))
            or not math.isfinite(self.interval_seconds)
            or self.interval_seconds < 1
        ):
            raise ValueError("O intervalo entre chamadas precisa ser de pelo menos um segundo.")

    @classmethod
    def from_settings(cls, settings_object=None):
        if settings_object is None:
            from django.conf import settings as settings_object

        return cls(
            **{
                name: getattr(settings_object, f"ETL_CEP_{name.upper()}", field.default)
                for name, field in cls.__dataclass_fields__.items()
            }
        )


@dataclass(frozen=True)
class LookupResult:
    cep: str
    status: str
    attempts: tuple
    address: object = None

    def as_dict(self):
        return {
            "cep": self.cep,
            "status": self.status,
            "attempts": [attempt.as_dict() for attempt in self.attempts],
            "address": self.address.as_dict() if self.address else None,
        }


class CepLookup:
    def __init__(self, policy, viacep=None, brasilapi=None, *, monotonic=None, sleep=None):
        self.policy = policy
        self.viacep = viacep if viacep is not None else ViaCEPClient()
        self.brasilapi = brasilapi if brasilapi is not None else BrasilAPIClient()
        self._monotonic = monotonic if monotonic is not None else time.monotonic
        self._sleep = sleep if sleep is not None else time.sleep
        self._started_at = None
        self._last_request_at = None
        self._queried_ceps = 0
        self.results = {}
        self.request_count = 0

    def _request(self, client, cep):
        now = self._monotonic()
        if self._started_at is None:
            self._started_at = now
        wait = (
            max(0, self.policy.interval_seconds - (now - self._last_request_at))
            if self._last_request_at is not None
            else 0
        )
        remaining = self.policy.budget_seconds - (now - self._started_at)
        if self.request_count >= self.policy.max_requests or remaining <= wait:
            return None
        if wait:
            self._sleep(wait)
        now = self._monotonic()
        remaining = self.policy.budget_seconds - (now - self._started_at)
        if remaining <= 0:
            return None
        self._last_request_at = now
        self.request_count += 1
        return client.query(cep, timeout=min(self.policy.timeout, remaining))

    def lookup(self, cep):
        if not valid_cep(cep):
            return LookupResult(cep, "formato_invalido", ())
        if cep in self.results:
            return self.results[cep]

        def save(status, attempts=(), address=None):
            result = LookupResult(cep, status, tuple(attempts), address)
            self.results[cep] = result
            return result

        if not self.policy.enabled:
            return save("nao_consultado")
        if self._queried_ceps >= self.policy.max_ceps:
            return save("limite_consulta")
        first = self._request(self.viacep, cep)
        if first is None:
            return save("limite_consulta")
        self._queried_ceps += 1
        attempts = [first]
        need_secondary = (
            self.policy.verify_secondary
            or first.status != "encontrado"
            or first.address is None
            or not first.address.specific
        )
        if need_secondary:
            second = self._request(self.brasilapi, cep)
            if second is not None:
                attempts.append(second)
            elif self.policy.verify_secondary:
                return save("limite_consulta", attempts)
        found = [
            attempt.address
            for attempt in attempts
            if attempt.status == "encontrado" and attempt.address is not None
        ]
        not_found = any(attempt.status == "nao_encontrado" for attempt in attempts)
        if found and (
            not_found
            or any(address.cep != cep for address in found)
            or any(addresses_diverge(found[0], address) for address in found[1:])
        ):
            return save("fontes_divergentes", attempts)
        if self.policy.verify_secondary and any(
            attempt.status in {"indisponivel", "invalido"} for attempt in attempts
        ):
            return save("consulta_indisponivel", attempts)
        if found:
            address = next((address for address in found if address.specific), found[0])
            return save("confirmado_api", attempts, address)
        if not_found:
            return save("nao_encontrado_api", attempts)
        return save("consulta_indisponivel", attempts)
