"""Decisões conservadoras após o pandas; somente o orquestrador acessa a rede."""

from .normalization import Change, Issue
from .reference_data import DF_NEIGHBORHOODS, comparison_key

RULE_VERSION = "3a.1+local2.0.1"


def _issue(row, field, code, message, *, severity="alerta", **details):
    row.issues.append(
        Issue(field, code, severity, message, {"versao_regra": RULE_VERSION, **details})
    )


def _neighborhood(value, uf, city):
    if uf == "DF" and comparison_key(city or "") == "brasilia":
        return DF_NEIGHBORHOODS.get(comparison_key(value), (value, value))
    return value, value


def _decide(row, original, result):
    values = row.values
    values["status_cep"] = result.status
    evidence = {
        "cep_consultado": result.cep,
        "resultado_consulta": result.status,
        "fontes": [attempt.source for attempt in result.attempts],
        "horarios": [attempt.queried_at.isoformat() for attempt in result.attempts],
    }
    _issue(
        row,
        "cep",
        "CEP_CONSULTA_EXTERNA",
        f"Resultado da consulta postal: {result.status}. Existência postal não comprova o endereço do cliente.",
        severity="info" if result.status == "confirmado_api" else "alerta",
        **evidence,
    )
    address = result.address
    if result.status != "confirmado_api" or address is None:
        return
    if (
        values["uf"] == address.uf == "DF"
        and values["cidade"]
        and comparison_key(values["cidade"]) != comparison_key(address.cidade)
    ):
        _issue(
            row,
            "cidade",
            "CEP_LOCALIDADE_DF_PENDENTE",
            "Nomenclaturas de localidade do DF precisam de revisão contextual; valores preservados sem inferir equivalência municipal.",
            decisao="pendente_revisao",
            valor_atual=values["cidade"],
            valor_proposto=address.cidade,
            **evidence,
        )
        return
    # Respostas com CEP diferente são rejeitadas já no cliente HTTP.
    conflicts = {
        field: {"valor_atual": values[field], "valor_proposto": proposed}
        for field, proposed in (("uf", address.uf), ("cidade", address.cidade))
        if values[field] and comparison_key(values[field]) != comparison_key(proposed)
    }
    if conflicts:
        values["status_cep"] = "conflito_geografico"
        _issue(
            row,
            "cep",
            "CEP_CONFLITO_GEOGRAFICO",
            "UF/cidade divergem da referência postal; cadastro preservado para revisão humana.",
            decisao="pendente_revisao",
            propostas=conflicts,
            **evidence,
        )
        return
    if not values["uf"] or not values["cidade"]:
        _issue(
            row,
            "bairro_informado",
            "BAIRRO_API_CONTEXTO_INCOMPLETO",
            "UF e cidade precisam estar presentes e coerentes para autorizar preenchimento do bairro.",
            decisao="pendente_revisao",
            valor_proposto=address.bairro,
            **evidence,
        )
        return
    if not address.bairro:
        _issue(
            row,
            "bairro_informado",
            "BAIRRO_NAO_INFORMADO_API",
            "A referência postal não informou bairro; valor atual preservado.",
            decisao="nao_informado_api",
            **evidence,
        )
        return
    proposed, grouping = _neighborhood(address.bairro, address.uf, address.cidade)
    current = values["bairro_informado"]
    if current:
        if comparison_key(current) == comparison_key(proposed):
            code, decision, severity = "BAIRRO_API_EQUIVALENTE", "equivalente", "info"
            message = "Bairro equivalente à referência postal; detalhe atual preservado."
        elif comparison_key(values["bairro_agrupamento"] or "") == comparison_key(proposed):
            code, decision, severity = "BAIRRO_API_PARCIAL", "validacao_parcial", "info"
            message = "A API informou o agrupamento do bairro; subdivisão cadastrada preservada."
        else:
            code, decision, severity = "BAIRRO_API_DIVERGENTE", "pendente_revisao", "alerta"
            message = (
                "Bairro difere da referência postal; sugestão registrada sem substituir o cadastro."
            )
        _issue(
            row,
            "bairro_informado",
            code,
            message,
            severity=severity,
            decisao=decision,
            valor_atual=current,
            valor_proposto=proposed,
            valor_aplicado=current,
            **evidence,
        )
        return
    raw_neighborhood = original.get("bairro_informado")
    if not address.specific or not (
        raw_neighborhood is None
        or isinstance(raw_neighborhood, str)
        and not raw_neighborhood.strip()
    ):
        _issue(
            row,
            "bairro_informado",
            "BAIRRO_API_SEM_EVIDENCIA_ESPECIFICA",
            "Evidência insuficiente ou entrada incompatível; bairro não preenchido automaticamente.",
            decisao="pendente_revisao",
            valor_proposto=proposed,
            **evidence,
        )
        return
    for field, value, code in (
        ("bairro_informado", proposed, "BAIRRO_PREENCHIDO_API"),
        ("bairro_agrupamento", grouping, "BAIRRO_AGRUPAMENTO_API"),
    ):
        row.changes.append(Change(field, original.get(field), value, code, RULE_VERSION))
        values[field] = value
    row.issues[:] = [issue for issue in row.issues if issue.code != "BAIRRO_AUSENTE"]
    _issue(
        row,
        "bairro_informado",
        "BAIRRO_PREENCHIDO_API",
        "Bairro ausente preenchido com referência específica e UF/cidade coerentes.",
        severity="info",
        decisao="preenchido_por_api",
        valor_atual=raw_neighborhood,
        valor_proposto=proposed,
        valor_aplicado=proposed,
        **evidence,
    )


def enrich_rows(rows, originals, lookup):
    """Enriquece apenas os CEPs aprovados localmente, sem modificar os brutos."""
    for row, original in zip(rows, originals, strict=True):
        if row.values["status_cep"] == "formato_valido_nao_consultado":
            _decide(row, original, lookup.lookup(row.values["cep"]))
        severities = {issue.severity for issue in row.issues}
        row.values["status_qualidade"] = (
            "invalido"
            if "erro" in severities
            else "com_alertas"
            if "alerta" in severities
            else "valido"
        )
