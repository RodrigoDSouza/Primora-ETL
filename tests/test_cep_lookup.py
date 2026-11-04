"""Postal contracts exercised through fake transports; no public endpoint is called."""

import io
import json
from datetime import UTC, datetime
from http.client import HTTPException, IncompleteRead
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest

from apps.etl.services.cep import (
    Address,
    Attempt,
    BrasilAPIClient,
    CepLookup,
    CepPolicy,
    ViaCEPClient,
)
from apps.etl.services.cep.clients import MAX_RESPONSE_BYTES, _NoRedirect

NOW = datetime(2026, 11, 3, 12, tzinfo=UTC)
ADDRESS = Address("01001000", "SP", "São Paulo", "Sé", "Praça da Sé")
VIA_PAYLOAD = {
    "cep": "01001-000",
    "uf": "SP",
    "localidade": "São Paulo",
    "bairro": "Sé",
    "logradouro": "Praça da Sé",
}
BRAZIL_PAYLOAD = {
    "cep": "01001000",
    "state": "SP",
    "city": "São Paulo",
    "neighborhood": "Sé",
    "street": "Praça da Sé",
}


class Response(io.BytesIO):
    def __init__(self, payload, *, status=200):
        super().__init__(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
        self.status = status


class Clock:
    def __init__(self):
        self.time = 0
        self.waits = []

    def monotonic(self):
        return self.time

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.time += seconds


def attempt(status="encontrado", *, address=ADDRESS, source="viacep", error=""):
    return Attempt(source, status, NOW, address if status == "encontrado" else None, error)


def lookup_with(primary, secondary=None, **policy_options):
    clock = Clock()
    via = Mock()
    via.query.return_value = primary
    brazil = Mock()
    brazil.query.return_value = secondary or attempt("indisponivel", source="brasilapi")
    lookup = CepLookup(
        CepPolicy(enabled=True, **policy_options),
        via,
        brazil,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )
    return lookup, via, brazil, clock


@pytest.mark.parametrize(
    "client_type,payload", [(ViaCEPClient, VIA_PAYLOAD), (BrasilAPIClient, BRAZIL_PAYLOAD)]
)
def test_clients_normalize_whitelisted_address_and_preserve_leading_zero(client_type, payload):
    transport = Mock(
        return_value=Response({**payload, "token": "never retain", "extra": {"email": "private"}})
    )
    result = client_type(transport, now=lambda: NOW).query("01001000", timeout=2)
    assert result.status == "encontrado"
    assert result.address == ADDRESS
    assert result.address.specific
    assert result.queried_at == NOW
    assert result.queried_at.utcoffset() is not None
    assert "never retain" not in json.dumps(result.as_dict())
    request = transport.call_args.args[0]
    assert request.get_method() == "GET"
    assert "01001000" in request.full_url
    assert request.data is None
    assert transport.call_args.kwargs == {"timeout": 2}


@pytest.mark.parametrize(
    "cep",
    [
        None,
        1001000,
        "00000000",
        "01001-000",
        "1234567",
        "010010000",
        "abcdefgh",
        "０１００１０００",
        "01001000\n",
    ],
)
@pytest.mark.parametrize("client_type", [ViaCEPClient, BrasilAPIClient])
def test_clients_reject_bad_or_zero_cep_without_http(client_type, cep):
    transport = Mock(side_effect=AssertionError("No HTTP permitted"))
    result = client_type(transport).query(cep, timeout=3)
    assert result.status == "invalido"
    transport.assert_not_called()


def test_viacep_absence_is_distinct_from_technical_failure():
    result = ViaCEPClient(Mock(return_value=Response({"erro": True}))).query("99999999", timeout=3)
    assert result.status == "nao_encontrado"
    assert result.address is None


@pytest.mark.parametrize("error_value", [1, 0, False, None, "false", [], {}])
def test_viacep_only_accepts_literal_absence_markers(error_value):
    result = ViaCEPClient(Mock(return_value=Response({"erro": error_value}))).query(
        "99999999", timeout=3
    )
    assert result.status == "indisponivel"
    assert result.error == "resposta_invalida"


@pytest.mark.parametrize(
    "failure", [HTTPException("private detail"), IncompleteRead(b"private detail", 100)]
)
def test_http_protocol_failure_is_sanitized(failure):
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.status = 200
    response.read.side_effect = failure
    result = ViaCEPClient(Mock(return_value=response)).query("01001000", timeout=3)
    assert result.status == "indisponivel"
    assert result.error == "resposta_invalida"
    assert "private detail" not in json.dumps(result.as_dict())


@pytest.mark.parametrize("field", ["cep", "uf", "localidade", "bairro", "logradouro"])
@pytest.mark.parametrize("unsafe", ["\x00", "\ud800", "\udfff", "\x1f", "\n", "\u200b"])
def test_unsafe_postal_text_never_reaches_persistence(field, unsafe):
    payload = {**VIA_PAYLOAD, field: VIA_PAYLOAD[field] + unsafe}
    result = ViaCEPClient(Mock(return_value=Response(payload))).query("01001000", timeout=3)
    assert result.status == "indisponivel"
    assert result.error == "resposta_invalida"
    assert result.address is None


@pytest.mark.parametrize(
    "failure,error",
    [
        (TimeoutError("private detail"), "timeout"),
        (URLError("private detail"), "falha_rede"),
        (URLError(TimeoutError()), "timeout"),
    ],
)
def test_technical_errors_are_sanitized(failure, error):
    result = ViaCEPClient(Mock(side_effect=failure)).query("01001000", timeout=3)
    assert result.status == "indisponivel"
    assert result.error == error
    assert "private" not in json.dumps(result.as_dict())


@pytest.mark.parametrize("status", [301, 400, 403, 404, 429, 500, 503])
def test_http_errors_are_unavailability(status):
    failure = HTTPError(
        "https://viacep.com.br/",
        status,
        "private server error",
        {},
        io.BytesIO(b"private response"),
    )
    result = ViaCEPClient(Mock(side_effect=failure)).query("01001000", timeout=3)
    assert result.status == "indisponivel"
    assert result.http_status == status
    assert result.error == "http_erro"


def test_brasilapi_aggregated_not_found_does_not_prove_absence():
    payload = {
        "type": "service_error",
        "message": "private error",
        "errors": [{"message": "timeout"}],
    }
    failure = HTTPError("https://brasilapi.com.br/", 404, "Not Found", {}, Response(payload))
    result = BrasilAPIClient(Mock(side_effect=failure)).query("01001000", timeout=3)
    assert result.status == "indisponivel"
    assert result.error == "nao_encontrado_agregado"
    assert "private" not in json.dumps(result.as_dict())


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        b"\xff",
        b"[]",
        b"null",
        {**VIA_PAYLOAD, "uf": None},
        {**VIA_PAYLOAD, "localidade": None},
        {**VIA_PAYLOAD, "bairro": 7},
        {**VIA_PAYLOAD, "cep": 1001000},
    ],
)
def test_invalid_payload_is_unavailability(payload):
    result = ViaCEPClient(Mock(return_value=Response(payload))).query("01001000", timeout=3)
    assert result.status == "indisponivel"
    assert result.error == "resposta_invalida"


def test_client_does_not_accept_an_address_for_another_cep():
    result = ViaCEPClient(Mock(return_value=Response({**VIA_PAYLOAD, "cep": "02002-000"}))).query(
        "01001000", timeout=3
    )
    assert result.status == "indisponivel"
    assert result.error == "cep_resposta_divergente"


def test_response_size_is_bounded():
    result = ViaCEPClient(Mock(return_value=Response(b" " * (MAX_RESPONSE_BYTES + 1)))).query(
        "01001000", timeout=3
    )
    assert result.error == "resposta_excessiva"


def test_redirect_handler_refuses_redirects():
    assert (
        _NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://other.invalid")
        is None
    )


@pytest.mark.parametrize(
    "client_type,payload,key",
    [(ViaCEPClient, VIA_PAYLOAD, "bairro"), (BrasilAPIClient, BRAZIL_PAYLOAD, "neighborhood")],
)
def test_nullable_neighborhood_is_valid_partial_evidence(client_type, payload, key):
    result = client_type(Mock(return_value=Response({**payload, key: None}))).query(
        "01001000", timeout=3
    )
    assert result.status == "encontrado"
    assert result.address.bairro is None
    assert not result.address.specific


def test_primary_specific_success_does_not_call_secondary_and_is_cached():
    lookup, via, brazil, clock = lookup_with(attempt())
    first = lookup.lookup("01001000")
    assert first.status == "confirmado_api"
    assert first.address == ADDRESS
    assert lookup.lookup("01001000") is first
    assert lookup.request_count == 1
    via.query.assert_called_once_with("01001000", timeout=3)
    brazil.query.assert_not_called()
    assert clock.waits == []


def test_timeout_falls_back_and_keeps_both_attempts():
    lookup, _, brazil, clock = lookup_with(
        attempt("indisponivel", error="timeout"), attempt(source="brasilapi")
    )
    result = lookup.lookup("01001000")
    assert result.status == "confirmado_api"
    assert len(result.attempts) == 2
    assert result.attempts[0].error == "timeout"
    assert lookup.request_count == 2
    brazil.query.assert_called_once()
    assert clock.waits == [1]


def test_not_found_and_unavailable_remain_separate():
    lookup, _, _, _ = lookup_with(attempt("nao_encontrado"))
    assert lookup.lookup("01001000").status == "nao_encontrado_api"
    lookup, _, _, _ = lookup_with(attempt("indisponivel"))
    assert lookup.lookup("01001000").status == "consulta_indisponivel"


def test_found_after_primary_absence_is_divergence():
    lookup, _, _, _ = lookup_with(attempt("nao_encontrado"), attempt(source="brasilapi"))
    result = lookup.lookup("01001000")
    assert result.status == "fontes_divergentes"
    assert result.address is None


@pytest.mark.parametrize(
    "address",
    [
        Address("01001000", "SP", "São Paulo", None),
        Address("01001000", "SP", "São Paulo", "Centro", "Rua X"),
        Address("01001000", "SP", "São Paulo", "Sé", None),
    ],
)
def test_partial_address_uses_fallback(address):
    lookup, _, brazil, _ = lookup_with(attempt(address=address), attempt(source="brasilapi"))
    result = lookup.lookup("01001000")
    assert result.status == "confirmado_api"
    assert result.address == ADDRESS
    brazil.query.assert_called_once()


@pytest.mark.parametrize(
    "address",
    [
        Address("01001000", "RJ", "São Paulo", "Sé", "Praça X"),
        Address("01001000", "SP", "Campinas", "Sé", "Praça X"),
        Address("01001000", "SP", "São Paulo", "Liberdade", "Praça X"),
        Address("02002000", "SP", "São Paulo", "Sé", "Praça X"),
    ],
)
def test_material_source_conflicts_require_review(address):
    lookup, _, _, _ = lookup_with(
        attempt(), attempt(source="brasilapi", address=address), verify_secondary=True
    )
    result = lookup.lookup("01001000")
    assert result.status == "fontes_divergentes"
    assert result.address is None


@pytest.mark.parametrize(
    "first,second,status",
    [
        ("Guará I", "Guará", "confirmado_api"),
        ("Guará", "Taguatinga", "fontes_divergentes"),
        ("Guará II", "Taguatinga", "fontes_divergentes"),
        ("Guará", "Taguatinga Norte", "fontes_divergentes"),
        ("Guará I", "Guará II", "fontes_divergentes"),
        ("Taguatinga Norte", "Taguatinga Sul", "fontes_divergentes"),
        ("Águas Claras Norte", "Norte (Águas Claras)", "confirmado_api"),
        ("Norte (Águas Claras)", "Sul (Águas Claras)", "fontes_divergentes"),
    ],
)
def test_df_hierarchy_uses_explicit_local_equivalences(first, second, status):
    detailed = Address("01001000", "DF", "Brasília", first, "Rua X")
    other = Address("01001000", "DF", "Brasília", second, "Rua X")
    lookup, _, _, _ = lookup_with(
        attempt(address=detailed), attempt(source="brasilapi", address=other), verify_secondary=True
    )
    result = lookup.lookup("01001000")
    assert result.status == status
    if result.address:
        assert result.address.bairro == first


@pytest.mark.parametrize(
    "bairro",
    [
        "Brasil",
        "Centro",
        "Cidade",
        "Distrito Federal",
        "Município",
        "Município inteiro",
        "Zona Rural",
        "São Paulo",
        "SP",
    ],
)
def test_generic_neighborhood_is_not_specific(bairro):
    assert not Address("01001000", "SP", "São Paulo", bairro, "Rua X").specific


def test_uf_full_name_is_generic_even_when_city_has_another_name():
    assert not Address("01001000", "BA", "Salvador", "Bahia", "Rua X").specific


@pytest.mark.parametrize("bairro", ["Guará", "Taguatinga", "Águas Claras", "Brasília"])
def test_df_parents_are_not_specific(bairro):
    assert not Address("01001000", "DF", "Brasília", bairro, "Rua X").specific


@pytest.mark.parametrize("bairro", ["Taguatinga/DF", "Taguatinga / DF"])
def test_generic_df_parent_aliases_do_not_authorize_enrichment(bairro):
    address = Address("01001000", "DF", "Brasília", bairro, "Rua X")
    assert not address.specific
    lookup, _, brazil, _ = lookup_with(attempt(address=address))
    result = lookup.lookup("01001000")
    assert not result.address.specific
    brazil.query.assert_called_once()


def test_default_policy_is_offline_and_rejects_invalid_input():
    via, brazil = Mock(), Mock()
    lookup = CepLookup(CepPolicy(), via, brazil)
    assert lookup.lookup("01001000").status == "nao_consultado"
    assert lookup.lookup("00000000").status == "formato_invalido"
    assert lookup.lookup("１２３４５６７８").status == "formato_invalido"
    assert lookup.request_count == 0
    via.query.assert_not_called()
    brazil.query.assert_not_called()


def test_unique_cep_and_request_limits_include_fallback():
    lookup, via, _, _ = lookup_with(attempt(), max_ceps=1)
    assert lookup.lookup("01001000").status == "confirmado_api"
    result = lookup.lookup("02002000")
    assert result.status == "limite_consulta"
    assert lookup.lookup("02002000") is result
    assert via.query.call_count == 1
    lookup, _, brazil, _ = lookup_with(attempt("indisponivel"), max_requests=1)
    assert lookup.lookup("01001000").status == "consulta_indisponivel"
    assert lookup.lookup("02002000").status == "limite_consulta"
    assert lookup.request_count == 1
    brazil.query.assert_not_called()


def test_budget_prevents_wait_or_new_call_after_deadline():
    lookup, _, brazil, clock = lookup_with(attempt("indisponivel"), budget_seconds=1)
    assert lookup.lookup("01001000").status == "consulta_indisponivel"
    brazil.query.assert_not_called()
    assert clock.waits == []
    clock.time = 2
    assert lookup.lookup("02002000").status == "limite_consulta"


@pytest.mark.parametrize("policy_options", [{"max_requests": 1}, {"budget_seconds": 1}])
def test_requested_cross_check_cannot_authorize_enrichment_when_limited(policy_options):
    lookup, _, brazil, _ = lookup_with(attempt(), verify_secondary=True, **policy_options)
    result = lookup.lookup("01001000")
    assert result.status == "limite_consulta"
    assert result.address is None
    assert result.attempts == (attempt(),)
    brazil.query.assert_not_called()


def test_requested_cross_check_cannot_authorize_enrichment_when_unavailable():
    lookup, _, brazil, _ = lookup_with(
        attempt(), attempt("indisponivel", source="brasilapi"), verify_secondary=True
    )
    result = lookup.lookup("01001000")
    assert result.status == "consulta_indisponivel"
    assert result.address is None
    assert result.attempts[0].address == ADDRESS
    assert len(result.attempts) == 2
    brazil.query.assert_called_once()


@pytest.mark.parametrize("status", ["indisponivel", "invalido"])
def test_requested_cross_check_cannot_use_secondary_success_when_primary_failed(status):
    lookup, _, brazil, _ = lookup_with(
        attempt(status), attempt(source="brasilapi"), verify_secondary=True
    )
    result = lookup.lookup("01001000")
    assert result.status == "consulta_indisponivel"
    assert result.address is None
    assert len(result.attempts) == 2
    assert result.attempts[1].address == ADDRESS
    brazil.query.assert_called_once()


def test_remaining_budget_caps_timeout():
    lookup, via, _, _ = lookup_with(attempt(), budget_seconds=0.5)
    assert lookup.lookup("01001000").status == "confirmado_api"
    via.query.assert_called_once_with("01001000", timeout=0.5)


@pytest.mark.parametrize(
    "options",
    [
        {"enabled": "yes"},
        {"verify_secondary": 1},
        {"timeout": 0},
        {"timeout": 11},
        {"timeout": float("nan")},
        {"max_ceps": 51},
        {"max_ceps": True},
        {"max_requests": 101},
        {"max_requests": 1.5},
        {"budget_seconds": 121},
        {"interval_seconds": 0},
        {"interval_seconds": float("inf")},
    ],
)
def test_policy_rejects_unbounded_or_invalid_configuration(options):
    with pytest.raises(ValueError):
        CepPolicy(**options)


def test_policy_reads_only_prefixed_settings():
    configured = CepPolicy.from_settings(
        SimpleNamespace(
            ETL_CEP_ENABLED=True, ETL_CEP_TIMEOUT=2, ETL_CEP_MAX_CEPS=2, OTHER="ignored"
        )
    )
    assert configured.enabled
    assert configured.timeout == 2
    assert configured.max_ceps == 2
    assert configured.max_requests == 10


def test_lookup_serialization_contains_sanitized_attempts_and_no_payload():
    lookup, _, _, _ = lookup_with(attempt())
    data = lookup.lookup("01001000").as_dict()
    assert set(data) == {"cep", "status", "attempts", "address"}
    assert set(data["attempts"][0]) == {
        "source",
        "status",
        "queried_at",
        "address",
        "error",
        "http_status",
    }
    assert data["address"]["cep"] == "01001000"
    json.dumps(data)
