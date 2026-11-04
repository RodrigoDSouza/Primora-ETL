"""Small postal clients: only a validated CEP crosses the HTTP boundary."""

import json
import math
import re
import socket
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ..reference_data import DF_NEIGHBORHOODS, UF_NAMES, comparison_key

MAX_RESPONSE_BYTES = 32 * 1024
_GENERIC = {
    "brasil",
    "centro",
    "cidade",
    "distrito federal",
    "municipio",
    "municipio inteiro",
    "zona rural",
    "rural",
    "nao informado",
    "sem informacao",
}
_DF_PARENTS = {"guara", "taguatinga", "aguas claras", "brasilia"}


def valid_cep(cep):
    return isinstance(cep, str) and re.fullmatch(r"[0-9]{8}", cep) is not None and cep != "00000000"


@dataclass(frozen=True)
class Address:
    cep: str
    uf: str
    cidade: str
    bairro: str | None
    logradouro: str | None = None

    @property
    def specific(self):
        if not self.bairro or not self.logradouro:
            return False
        key = comparison_key(self.bairro)
        if self.uf == "DF" and comparison_key(self.cidade) == "brasilia":
            alias = DF_NEIGHBORHOODS.get(key)
            if alias:
                key = comparison_key(alias[0])
        generic = _GENERIC | {
            comparison_key(self.cidade),
            comparison_key(self.uf),
            comparison_key(UF_NAMES.get(self.uf, self.uf)),
        }
        if self.uf == "DF":
            generic |= _DF_PARENTS
        return key not in generic

    def as_dict(self):
        return {key: getattr(self, key) for key in ("cep", "uf", "cidade", "bairro", "logradouro")}


@dataclass(frozen=True)
class Attempt:
    source: str
    status: str
    queried_at: datetime
    address: Address | None = None
    error: str = ""
    http_status: int | None = None

    def as_dict(self):
        return {
            "source": self.source,
            "status": self.status,
            "queried_at": self.queried_at.isoformat(),
            "address": self.address.as_dict() if self.address else None,
            "error": self.error,
            "http_status": self.http_status,
        }


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _text(value, *, required=False):
    if value is None and not required:
        return None
    if (
        not isinstance(value, str)
        or len(value) > 500
        or any(unicodedata.category(char) in {"Cc", "Cs", "Cf"} for char in value)
    ):
        raise ValueError("campo_invalido")
    value = " ".join(value.split())
    if required and not value:
        raise ValueError("campo_ausente")
    return value or None


class _PostalClient:
    source = ""
    endpoint = ""

    def __init__(self, transport=None, *, now=None):
        self._transport = transport if transport is not None else build_opener(_NoRedirect()).open
        self._now = now if now is not None else lambda: datetime.now(UTC)

    def query(self, cep, *, timeout):
        queried_at = self._now()

        def attempt(status, *, address=None, error="", http_status=None):
            return Attempt(self.source, status, queried_at, address, error, http_status)

        if not valid_cep(cep):
            return attempt("invalido", error="cep_invalido")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or not 0 < timeout <= 10
        ):
            raise ValueError("Timeout deve estar entre zero e dez segundos.")
        request = Request(
            self.endpoint.format(cep=cep),
            headers={"Accept": "application/json", "User-Agent": "Primora-ETL/3A"},
            method="GET",
        )
        status = None
        try:
            try:
                response = self._transport(request, timeout=timeout)
            except HTTPError as exc:
                response = exc
            with response:
                status = response.status if hasattr(response, "status") else response.code
                if status != 200 and not (self.source == "brasilapi" and status == 404):
                    return attempt("indisponivel", error="http_erro", http_status=status)
                body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                return attempt("indisponivel", error="resposta_excessiva", http_status=status)
            payload = json.loads(body.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("resposta_invalida")
            if self.source == "brasilapi" and status == 404:
                error = (
                    "nao_encontrado_agregado"
                    if payload.get("type") == "service_error"
                    else "http_erro"
                )
                return attempt("indisponivel", error=error, http_status=status)
            if self.source == "viacep" and (
                payload.get("erro") is True or payload.get("erro") == "true"
            ):
                return attempt("nao_encontrado", http_status=status)
            if self.source == "viacep" and "erro" in payload:
                return attempt("indisponivel", error="resposta_invalida", http_status=status)
            address = self._address(payload)
            if address.cep != cep:
                return attempt("indisponivel", error="cep_resposta_divergente", http_status=status)
            return attempt("encontrado", address=address, http_status=status)
        except (TimeoutError, socket.timeout):
            return attempt("indisponivel", error="timeout", http_status=status)
        except URLError as exc:
            error = "timeout" if isinstance(exc.reason, TimeoutError) else "falha_rede"
            return attempt("indisponivel", error=error, http_status=status)
        except (OSError, ConnectionError):
            return attempt("indisponivel", error="falha_rede", http_status=status)
        except HTTPException:
            return attempt("indisponivel", error="resposta_invalida", http_status=status)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            return attempt("indisponivel", error="resposta_invalida", http_status=status)

    def _address(self, payload):
        cep = _text(payload.get("cep"), required=True)
        if re.fullmatch(r"[0-9]{5}-[0-9]{3}", cep):
            cep = cep.replace("-", "")
        if not valid_cep(cep):
            raise ValueError("cep_resposta_invalido")
        uf_key, city_key, neighborhood_key, street_key = self.fields
        uf = _text(payload.get(uf_key), required=True)
        if uf not in UF_NAMES:
            raise ValueError("uf_resposta_invalida")
        return Address(
            cep=cep,
            uf=uf,
            cidade=_text(payload.get(city_key), required=True),
            bairro=_text(payload.get(neighborhood_key)),
            logradouro=_text(payload.get(street_key)),
        )


class ViaCEPClient(_PostalClient):
    source = "viacep"
    endpoint = "https://viacep.com.br/ws/{cep}/json/"
    fields = ("uf", "localidade", "bairro", "logradouro")


class BrasilAPIClient(_PostalClient):
    source = "brasilapi"
    endpoint = "https://brasilapi.com.br/api/cep/v2/{cep}"
    fields = ("state", "city", "neighborhood", "street")


def addresses_diverge(first, second):
    """Compare only explicit equivalences; a broad parent is partial evidence."""
    if (
        first.cep != second.cep
        or first.uf != second.uf
        or comparison_key(first.cidade) != comparison_key(second.cidade)
    ):
        return True
    if not first.bairro or not second.bairro:
        return False
    first_key, second_key = comparison_key(first.bairro), comparison_key(second.bairro)
    if first_key == second_key:
        return False
    if first.uf == "DF" and comparison_key(first.cidade) == "brasilia":
        first_alias, second_alias = (
            DF_NEIGHBORHOODS.get(first_key),
            DF_NEIGHBORHOODS.get(second_key),
        )
        if first_alias and second_alias:
            if first_alias[1] != second_alias[1]:
                return True
            if first_alias[0] == second_alias[0]:
                return False
            if first_alias[1] == second_alias[1] and (
                first_alias[0] == first_alias[1] or second_alias[0] == second_alias[1]
            ):
                return False
    generic = _GENERIC | {
        comparison_key(first.cidade),
        comparison_key(first.uf),
        comparison_key(UF_NAMES.get(first.uf, first.uf)),
    }
    if first.uf == "DF":
        generic |= _DF_PARENTS
    return first_key not in generic and second_key not in generic
