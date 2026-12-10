"""Projeção lógica Gold: leitura por execução e recorte reproduzível de revisão.

Não grava tabelas, snapshots, métricas ou eventos. Os locks de captura coordenam
uma leitura consistente com os comandos de revisão; o cálculo ocorre em memória.
"""

import copy
import hashlib
import json
from collections import Counter
from datetime import date, datetime
from importlib.metadata import version
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q

from apps.etl.models import (
    AvaliacaoRegistro,
    ClienteTratado,
    DecisaoRevisao,
    ExecucaoETL,
    PendenciaRevisao,
    ResultadoValidacao,
    RevisaoRegistro,
)

from . import cep_enrichment, normalization, review
from .audit import operation_context
from .cep import Address, Attempt
from .cep.lookup import LookupResult

POLICY_VERSION = "gold.2"
LOCAL_VERSION = "2.0.3"
LOCAL_VERSIONS = frozenset({"2.0.1", "2.0.2", LOCAL_VERSION})
REVIEW_VERSION = "5a.1"
POSTAL_VERSION = "3a.1+local2.0.3"
POSTAL_VERSIONS = frozenset(
    {
        "3a.1+local2.0.1",
        "3a.1+local2.0.1-2f",
        "3a.1+local2.0.2",
        "3a.1+local2.0.2-2f",
        POSTAL_VERSION,
        POSTAL_VERSION + "-2f",
    }
)
LOCAL_CODES = frozenset(
    {
        "TIPO_INVALIDO",
        "CNPJ_AUSENTE",
        "CNPJ_ESTRUTURA_INVALIDA",
        "CNPJ_EXCEDE_LIMITE",
        "CNPJ_SEQUENCIA_REPETIDA",
        "CNPJ_VERIFICADOR_INVALIDO",
        "TELEFONE_FORMATO_INVALIDO",
        "TELEFONE_DDD_OU_TAMANHO",
        "TELEFONE_INVALIDO",
        "EMAIL_SINTAXE_INVALIDA",
        "CEP_AUSENTE",
        "CEP_FORMATO_INVALIDO",
        "CEP_ZERADO",
        "UF_AUSENTE",
        "UF_INVALIDA",
        "CIDADE_AUSENTE",
        "BAIRRO_AUSENTE",
        "BAIRRO_CONTEXTO_NAO_CONFIRMADO",
        "DATA_AUSENTE",
        "DATA_INVALIDA",
        "DATA_AMBIGUA",
        "DATA_FORMATO_NAO_SUPORTADO",
        "ID_AUSENTE",
        "RAZAO_AUSENTE",
        "ID_DUPLICADO",
        "EMAIL_DUPLICADO",
    }
)
POSTAL_CODES = frozenset(
    {
        "CEP_CONSULTA_EXTERNA",
        "CEP_LOCALIDADE_DF_PENDENTE",
        "CEP_CONFLITO_GEOGRAFICO",
        "BAIRRO_API_CONTEXTO_INCOMPLETO",
        "BAIRRO_NAO_INFORMADO_API",
        "BAIRRO_API_EQUIVALENTE",
        "BAIRRO_API_PARCIAL",
        "BAIRRO_API_DIVERGENTE",
        "BAIRRO_API_SEM_EVIDENCIA_ESPECIFICA",
        "BAIRRO_PREENCHIDO_API",
    }
)
NONBLOCKING_ALERTS = frozenset(
    {
        "EMAIL_DUPLICADO",
        "BAIRRO_NAO_INFORMADO_API",
        "CNPJ_VERIFICADOR_INVALIDO",
    }
)
NONBLOCKING_POSTAL = frozenset({"confirmado_api", "consulta_indisponivel", "limite_consulta"})
REFERENCE_KEYS = frozenset(
    {
        "execucao_id",
        "versao_politica",
        "versao_normalizacao",
        "versao_revisao",
        "pendencias_ids",
        "decisoes_ids",
        "revisoes_diretas_ids",
        "avaliacao_lote_id",
        "sha256_base",
        "sha256_revisoes",
        "dependencias",
    }
)


def _json_default(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    raise TypeError("Valor não serializável na projeção Gold.")


def _digest(value):
    payload = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
        default=_json_default,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _model_data(instance, exclude=()):
    return {
        field.attname: getattr(instance, field.attname)
        for field in instance._meta.concrete_fields
        if field.name not in exclude
    }


def _by_client(items, attribute="cliente_id"):
    grouped = {}
    for item in items:
        grouped.setdefault(getattr(item, attribute), []).append(item)
    return grouped


@transaction.atomic
def _capture(execucao_id, user):
    execution = ExecucaoETL.objects.select_related("arquivo", "execucao_origem").get(
        pk=execucao_id, arquivo__usuario=user
    )
    source = execution.execucao_origem
    if (
        execution.tipo != ExecucaoETL.Tipo.TRATAMENTO
        or execution.status not in review.COMPLETE
        or source is None
        or source.tipo != ExecucaoETL.Tipo.IMPORTACAO
        or source.status != ExecucaoETL.Status.CONCLUIDO
        or source.arquivo_id != execution.arquivo_id
        or execution.versao_regras not in LOCAL_VERSIONS | POSTAL_VERSIONS
    ):
        raise ValidationError("A Gold exige snapshot concluído e versão de tratamento suportada.")
    # Os serviços de revisão também bloqueiam ClienteTratado antes de qualquer
    # proposta/decisão. Ordem fixa evita ciclos entre projeções concorrentes.
    clients = list(
        ClienteTratado.objects.filter(execucao=execution)
        .select_related(
            "registro_bruto__execucao",
            "execucao__arquivo",
            "consulta_cep",
        )
        .order_by("pk")
        .select_for_update(of=("self",))
    )
    raw_ids = set(source.registros.values_list("pk", flat=True))
    if (
        not clients
        or len(clients) != execution.total_linhas
        or len(raw_ids) != source.total_linhas
        or len(clients) != len(raw_ids)
        or {client.registro_bruto_id for client in clients} != raw_ids
        or any(
            client.consulta_cep_id and client.consulta_cep.execucao_id != execution.pk
            for client in clients
        )
    ):
        raise ValidationError(
            "Snapshot incompleto ou com vínculos inconsistentes; nenhuma linha foi omitida."
        )
    ids = [client.pk for client in clients]
    validations = list(
        ResultadoValidacao.objects.filter(Q(execucao=execution) | Q(cliente_id__in=ids))
        .select_related(
            "cliente__execucao__arquivo",
            "cliente__registro_bruto__execucao",
            "cliente__consulta_cep",
        )
        .order_by("pk")
    )
    pendings = list(
        PendenciaRevisao.objects.filter(Q(execucao=execution) | Q(cliente_id__in=ids)).order_by(
            "criado_em", "pk"
        )
    )
    validation_map = {item.pk: item for item in validations}
    client_map = {item.pk: item for item in clients}
    for item in validations:
        if (
            item.execucao_id != execution.pk
            or item.cliente_id not in client_map
            or item.severidade not in ResultadoValidacao.Severidade.values
            or not isinstance(item.detalhes, dict)
        ):
            raise ValidationError("Evidências incompatíveis com a execução selecionada.")
    for item in pendings:
        validation = validation_map.get(item.validacao_origem_id)
        client = client_map.get(item.cliente_id)
        if (
            item.execucao_id != execution.pk
            or client is None
            or validation is None
            or validation.cliente_id != item.cliente_id
            or item.registro_bruto_id != client.registro_bruto_id
            or item.consulta_cep_id not in (None, client.consulta_cep_id)
        ):
            raise ValidationError("Pendências incompatíveis com a execução selecionada.")
        item.validacao_origem = validation
        item.cliente = client
    decisions = list(
        DecisaoRevisao.objects.filter(pendencia__in=pendings)
        .select_related("evento")
        .order_by("decidido_em", "pk")
    )
    pending_map = {item.pk: item for item in pendings}
    for item in decisions:
        item.pendencia = pending_map[item.pendencia_id]
    # Revisões diretas são capturadas depois dos locks de ClienteTratado, na
    # mesma ordem usada pelos comandos de correção e revalidação.
    direct_revisions = list(
        RevisaoRegistro.objects.filter(execucao=execution, cliente_id__in=ids)
        .select_related("evento")
        .order_by("cliente_id", "versao", "criado_em", "pk")
    )
    if any(
        item.usuario_id != execution.arquivo.usuario_id
        or item.execucao_id != execution.pk
        or item.cliente_id not in client_map
        or item.evento.execucao_id != execution.pk
        or item.evento.registro_id != str(item.cliente_id)
        or item.evento.operacao != "correcao_manual"
        or item.evento.resultado != "sucesso"
        or item.evento.codigo_regra != "REVISAO_DIRETA"
        for item in direct_revisions
    ):
        raise ValidationError("Evidências de correção direta incompatíveis com a execução.")
    # Uma avaliação direta só pode existir como parte de um lote iniciado
    # por ao menos uma revisão direta. Sem revisões, não há lote válido a
    # capturar e evitamos uma consulta que necessariamente retornaria vazio.
    direct_assessments = (
        list(
            AvaliacaoRegistro.objects.filter(execucao=execution)
            .select_related("revisao")
            .order_by("criado_em", "lote_id", "cliente_id")
        )
        if direct_revisions
        else []
    )
    if any(
        item.execucao_id != execution.pk
        or item.cliente_id not in client_map
        or item.revisao_id is not None
        and (item.revisao.execucao_id != execution.pk or item.revisao.cliente_id != item.cliente_id)
        or item.situacao not in AvaliacaoRegistro.Situacao.values
        or not isinstance(item.valores_efetivos, dict)
        or not isinstance(item.ocorrencias, list)
        or any(
            not isinstance(issue, dict)
            or not {"campo", "codigo", "severidade", "mensagem"}.issubset(issue)
            or issue["severidade"] not in {"erro", "alerta"}
            for issue in item.ocorrencias
        )
        for item in direct_assessments
    ):
        raise ValidationError("Avaliação da revisão direta incompatível com a execução.")
    clients.sort(key=lambda item: (item.registro_bruto.numero_linha, item.pk))
    return (
        execution,
        clients,
        validations,
        pendings,
        decisions,
        direct_revisions,
        direct_assessments,
    )


def _reference(
    execution,
    clients,
    validations,
    pendings,
    decisions,
    direct_revisions,
    direct_assessments,
    reference,
):
    base_hash = _digest(
        {
            "execucao": _model_data(execution),
            "fonte": _model_data(execution.execucao_origem),
            "clientes": [_model_data(item) for item in clients],
            "brutos": [_model_data(item.registro_bruto) for item in clients],
            "validacoes": [_model_data(item) for item in validations],
            "consultas": [
                _model_data(item.consulta_cep) for item in clients if item.consulta_cep_id
            ],
        }
    )
    versions = {
        "execucao_id": str(execution.pk),
        "versao_politica": POLICY_VERSION,
        "versao_normalizacao": LOCAL_VERSION,
        "versao_revisao": REVIEW_VERSION,
        "dependencias": {
            name: version(name) for name in ("pandas", "phonenumbers", "email-validator")
        },
    }
    if reference is not None:
        if (
            not isinstance(reference, dict)
            or set(reference) != REFERENCE_KEYS
            or any(reference[key] != value for key, value in versions.items())
            or reference["sha256_base"] != base_hash
        ):
            raise ValidationError(
                "Referência Gold incompatível com a execução, política ou evidências."
            )
        for key in ("pendencias_ids", "decisoes_ids", "revisoes_diretas_ids"):
            values = reference[key]
            if (
                not isinstance(values, list)
                or any(not isinstance(value, str) for value in values)
                or len(values) != len(set(values))
            ):
                raise ValidationError("Recorte Gold inválido.")
        pending_ids, decision_ids = set(reference["pendencias_ids"]), set(reference["decisoes_ids"])
        direct_revision_ids = set(reference["revisoes_diretas_ids"])
        assessment_batch_id = reference["avaliacao_lote_id"]
        if assessment_batch_id is not None and not isinstance(assessment_batch_id, str):
            raise ValidationError("Lote de avaliação direta inválido.")
        direct_assessments = (
            [item for item in direct_assessments if str(item.lote_id) == assessment_batch_id]
            if assessment_batch_id is not None
            else []
        )
        pendings = [item for item in pendings if str(item.pk) in pending_ids]
        decisions = [item for item in decisions if str(item.pk) in decision_ids]
        direct_revisions = [
            item for item in direct_revisions if str(item.pk) in direct_revision_ids
        ]
        if (
            {str(item.pk) for item in pendings} != pending_ids
            or {str(item.pk) for item in decisions} != decision_ids
            or {str(item.pk) for item in direct_revisions} != direct_revision_ids
            or reference["avaliacao_lote_id"]
            != (str(direct_assessments[0].lote_id) if direct_assessments else None)
            or any(str(item.pendencia_id) not in pending_ids for item in decisions)
        ):
            raise ValidationError("O recorte contém referências indisponíveis nesta execução.")
    else:
        latest_batch = (
            max(direct_assessments, key=lambda item: (item.criado_em, str(item.lote_id))).lote_id
            if direct_assessments
            else None
        )
        direct_assessments = (
            [item for item in direct_assessments if item.lote_id == latest_batch]
            if latest_batch
            else []
        )
    if direct_assessments and (
        len(direct_assessments) != len(clients)
        or {item.cliente_id for item in direct_assessments} != {item.pk for item in clients}
    ):
        raise ValidationError("O último lote de avaliação direta não contém todos os registros.")
    revision_hash = _digest(
        {
            # Situação atual é mutável: o estado do recorte vem das decisões incluídas.
            "pendencias": [_model_data(item, exclude=("situacao",)) for item in pendings],
            "decisoes": [
                {"decisao": _model_data(item), "evento": _model_data(item.evento)}
                for item in decisions
            ],
            "revisoes_diretas": [
                {"revisao": _model_data(item), "evento": _model_data(item.evento)}
                for item in direct_revisions
            ],
            "avaliacoes_diretas": [_model_data(item) for item in direct_assessments],
        }
    )
    result = {
        **versions,
        "sha256_base": base_hash,
        "sha256_revisoes": revision_hash,
        "pendencias_ids": [str(item.pk) for item in pendings],
        "decisoes_ids": [str(item.pk) for item in decisions],
        "revisoes_diretas_ids": [str(item.pk) for item in direct_revisions],
        "avaliacao_lote_id": str(direct_assessments[0].lote_id) if direct_assessments else None,
    }
    if reference is not None and result != reference:
        raise ValidationError("As evidências do recorte Gold não correspondem à referência.")
    return result, pendings, decisions, direct_revisions, direct_assessments


def _valid_decision(decision, current, owner_id):
    """Confere a evidência terminal e reutiliza os validadores da revisão."""
    pending, event = decision.pendencia, decision.evento
    approved = decision.resultado == DecisaoRevisao.Resultado.APROVADA
    if (
        decision.resultado not in DecisaoRevisao.Resultado.values
        or decision.usuario_id != owner_id
        or event.usuario_iniciador_id != owner_id
        or event.usuario_decisor_id != owner_id
        or event.operacao != ("correcao_aprovada" if approved else "correcao_rejeitada")
        or event.origem != "usuario"
        or event.resultado != "sucesso"
        or event.execucao_id != pending.execucao_id
        or event.arquivo_id != pending.cliente.execucao.arquivo_id
        or event.entidade != "cliente_tratado"
        or event.registro_id != str(pending.cliente_id)
        or event.codigo_regra != "REVISAO_HUMANA"
        or event.versao_regra != REVIEW_VERSION
        or pending.versao_contrato != REVIEW_VERSION
        or decision.versao_regras not in LOCAL_VERSIONS
        or not isinstance(decision.justificativa, str)
        or not decision.justificativa.strip()
        or len(decision.justificativa) > 2000
    ):
        return False
    try:
        proposed = review._proposal(pending.valores_propostos)
        if pending.campos != sorted(proposed) or not isinstance(pending.valores_anteriores, dict):
            return False
        if pending.origem == PendenciaRevisao.Origem.POSTAL:
            if (
                pending.proposta_por_id is not None
                or pending.consulta_cep_id != pending.cliente.consulta_cep_id
                or pending.cliente.consulta_cep is None
                or pending.cliente.consulta_cep.versao_regra != POSTAL_VERSION
                or proposed != review._postal_proposal(pending.validacao_origem)
            ):
                return False
        elif pending.origem == PendenciaRevisao.Origem.USUARIO:
            validation = pending.validacao_origem
            if (
                pending.proposta_por_id != owner_id
                or set(proposed) != {validation.campo}
                or validation.codigo_regra != review.MISSING_CODES.get(validation.campo)
                or pending.valores_anteriores.get(validation.campo) not in (None, "")
            ):
                return False
        else:
            return False
        if approved:
            context = set(proposed)
            if context & {"uf", "cidade", "bairro_informado"}:
                context.update({"uf", "cidade", "bairro_informado", "bairro_agrupamento", "cep"})
            if any(current[field] != pending.valores_anteriores.get(field) for field in context):
                return False
            expected, validation_result = review._validated(current, proposed)
            if (
                expected != decision.valores_aprovados
                or validation_result != decision.validacao_aprovacao
            ):
                return False
        else:
            expected = {}
            if decision.valores_aprovados != {} or decision.validacao_aprovacao != {}:
                return False
        return decision.valores_anteriores == {
            field: current[field] for field in set(proposed) | set(expected)
        }
    except (ValidationError, ValueError, TypeError, KeyError):
        return False


def _issue(field, code, severity, message, origin, reference_id=None, details=None):
    blocking = severity == "erro" or severity == "alerta" and code not in NONBLOCKING_ALERTS
    if code == "CEP_CONSULTA_EXTERNA" and severity == "alerta":
        blocking = (details or {}).get("resultado_consulta") not in NONBLOCKING_POSTAL
    return {
        "campo": field,
        "codigo": code,
        "severidade": severity,
        "mensagem": message,
        "origem": origin,
        "referencia_id": str(reference_id) if reference_id is not None else None,
        "bloqueante": blocking,
    }


def _postal(client, effective, local_row):
    consultation = client.consulta_cep
    if consultation is None:
        return None, []
    try:
        if consultation.cep != effective["cep"] or consultation.versao_regra not in POSTAL_VERSIONS:
            raise ValueError
        address = Address(**consultation.endereco) if consultation.endereco else None
        if consultation.resultado == "confirmado_api" and (
            address is None or address.cep != effective["cep"]
        ):
            raise ValueError
        attempts = tuple(
            Attempt(item["source"], item["status"], datetime.fromisoformat(item["queried_at"]))
            for item in consultation.tentativas
        )
        if consultation.resultado == "confirmado_api" and not any(
            attempt.status == "encontrado" for attempt in attempts
        ):
            raise ValueError
        scratch = normalization.RowResult(
            values={**copy.deepcopy(effective), "status_cep": local_row.values["status_cep"]}
        )
        cep_enrichment._decide(
            scratch,
            effective,
            LookupResult(consultation.cep, consultation.resultado, attempts, address),
        )
        issues = [
            _issue(
                item.field,
                item.code,
                item.severity,
                item.message,
                "postal_reavaliado",
                consultation.pk,
                item.details,
            )
            for item in scratch.issues
            if item.code != "BAIRRO_PREENCHIDO_API"
        ]
        if scratch.changes:
            # Revalidar uma sugestão não autoriza preencher dados na Gold.
            issues.append(
                _issue(
                    "bairro_informado",
                    "GOLD_PREENCHIMENTO_NAO_APLICADO",
                    "alerta",
                    "Referência postal disponível, mas o preenchimento exige tratamento ou decisão explícita.",
                    "gold",
                )
            )
        return scratch.values["status_cep"], issues
    except (ValueError, TypeError, KeyError, AttributeError):
        return None, [
            _issue(
                "cep",
                "GOLD_EVIDENCIA_POSTAL_INVALIDA",
                "erro",
                "Evidência postal incompatível com os valores efetivos.",
                "gold",
            )
        ]


def project_gold(*, execucao_id, user, versao_politica=POLICY_VERSION, referencia=None):
    """Retorna dict JSON-safe com registros, indicadores, referência e SHA-256.

    Reenviar `referencia` reproduz o recorte anterior, mesmo com novas revisões.
    Referências indisponíveis, alteradas ou de outra execução são recusadas.
    """
    operation_context(user)
    if not user.is_active:
        raise PermissionDenied
    if (
        versao_politica != POLICY_VERSION
        or normalization.RULE_VERSION != LOCAL_VERSION
        or review.CONTRACT_VERSION != REVIEW_VERSION
        or cep_enrichment.RULE_VERSION != POSTAL_VERSION
    ):
        raise ValidationError("Versão de política Gold ou de suas regras não suportada.")
    (
        execution,
        clients,
        validations,
        pendings,
        decisions,
        direct_revisions,
        direct_assessments,
    ) = _capture(execucao_id, user)
    (
        reference,
        pendings,
        decisions,
        direct_revisions,
        direct_assessments,
    ) = _reference(
        execution,
        clients,
        validations,
        pendings,
        decisions,
        direct_revisions,
        direct_assessments,
        referencia,
    )
    client_values = {item.pk: review._snapshot(item) for item in clients}
    applied, rejected, invalid = {}, {}, {}
    for decision in decisions:
        client_id = decision.pendencia.cliente_id
        if not _valid_decision(decision, client_values[client_id], execution.arquivo.usuario_id):
            invalid[decision.pendencia_id] = decision
        elif decision.resultado == "aprovada":
            client_values[client_id].update(copy.deepcopy(decision.valores_aprovados))
            applied[decision.pendencia_id] = decision
        else:
            rejected[decision.pendencia_id] = decision
    revisions_by_client = _by_client(direct_revisions)
    latest_direct_revision = {
        client_id: items[-1] for client_id, items in revisions_by_client.items()
    }
    direct_fields_by_client = {
        client_id: {field for item in items for field in item.campos_alterados}
        for client_id, items in revisions_by_client.items()
    }
    assessments_by_client = {item.cliente_id: item for item in direct_assessments}
    for client in clients:
        latest = latest_direct_revision.get(client.pk)
        if latest is None:
            continue
        assessment = assessments_by_client.get(client.pk)
        if (
            assessment is None
            or assessment.revisao_id != latest.pk
            or not isinstance(latest.valores_efetivos, dict)
            or not isinstance(latest.campos_alterados, list)
            or any(
                field not in review._snapshot(client) or field not in assessment.valores_efetivos
                for field in direct_fields_by_client[client.pk]
            )
        ):
            raise ValidationError(
                "Existe correção direta sem avaliação correspondente; a Gold não pode publicar valores desatualizados."
            )
        # A elegibilidade é recalculada sobre os valores compostos mais abaixo.
        # Mesmo uma avaliação PENDENTE pode ter seu bloqueio complementado por
        # uma decisão legada válida em campo que não foi alterado diretamente.
        for field in direct_fields_by_client[client.pk]:
            client_values[client.pk][field] = copy.deepcopy(assessment.valores_efetivos[field])
    # O snapshot tratado pode conter CNPJ nulo porque a normalização anterior
    # descartou um valor estruturalmente inválido. Para reconstruir o diagnóstico
    # correto na Gold, revalidamos esse campo com a evidência bruta, sem substituir
    # o valor efetivo publicado no snapshot.
    local_inputs = []
    for client in clients:
        values = copy.deepcopy(client_values[client.pk])
        if values.get("cnpj") is None:
            original_cnpj = client.registro_bruto.dados_originais.get("cnpj")
            if original_cnpj is not None and original_cnpj != "":
                values["cnpj"] = original_cnpj
        local_inputs.append(values)
    local_rows = normalization.normalize_records(local_inputs)
    validations_by_client = _by_client(validations)
    pending_by_client = _by_client(pendings)
    applied_by_client = {}
    rejected_by_client = {}
    for item in applied.values():
        applied_by_client.setdefault(item.pendencia.cliente_id, []).append(item)
    for item in rejected.values():
        rejected_by_client.setdefault(item.pendencia.cliente_id, []).append(item)
    records = []
    for client, local_row in zip(clients, local_rows, strict=True):
        effective = client_values[client.pk]
        effective["bairro_agrupamento"] = local_row.values["bairro_agrupamento"]
        issues = [
            _issue(item.field, item.code, item.severity, item.message, "local_reavaliado")
            for item in local_row.issues
        ]
        postal_status, postal_issues = _postal(client, effective, local_row)
        issues.extend(postal_issues)
        client_validations = validations_by_client.get(client.pk, [])
        if client.consulta_cep_id is None and (
            client.status_cep
            not in {"ausente", "formato_invalido", "valor_zerado", "formato_valido_nao_consultado"}
            or any(item.codigo_regra in POSTAL_CODES for item in client_validations)
        ):
            issues.append(
                _issue(
                    "cep",
                    "GOLD_EVIDENCIA_POSTAL_AUSENTE",
                    "erro",
                    "O snapshot postal não possui a consulta de origem necessária para revalidação.",
                    "gold",
                )
            )
        client_approved = applied_by_client.get(client.pk, [])
        client_rejected = rejected_by_client.get(client.pk, [])
        corrected = {
            field for item in client_approved for field in item.valores_aprovados
        } | direct_fields_by_client.get(client.pk, set())
        recalculated = {(item["campo"], item["codigo"]) for item in issues}
        for item in client_validations:
            if item.codigo_regra in LOCAL_CODES:
                current_cnpj_structure_issue = any(
                    field == "cnpj" and code in {"CNPJ_ESTRUTURA_INVALIDA", "CNPJ_EXCEDE_LIMITE"}
                    for field, code in recalculated
                )
                historical_cnpj_structure_code = item.codigo_regra in {
                    "CNPJ_ESTRUTURA_INVALIDA",
                    "CNPJ_EXCEDE_LIMITE",
                }
                keep = (
                    item.severidade == "erro"
                    and item.campo not in corrected
                    and (item.campo, item.codigo_regra) not in recalculated
                    and not (
                        item.campo == "cnpj"
                        and historical_cnpj_structure_code
                        and current_cnpj_structure_issue
                    )
                )
            elif item.codigo_regra in POSTAL_CODES:
                keep = postal_status is None
            else:
                keep = True  # Regra desconhecida não é resolvida implicitamente.
            if keep:
                issues.append(
                    _issue(
                        item.campo,
                        item.codigo_regra,
                        item.severidade,
                        item.mensagem,
                        "historico_preservado",
                        item.pk,
                        item.detalhes,
                    )
                )
        # A avaliação direta comprova que a revisão foi submetida à validação
        # completa. A elegibilidade é recalculada abaixo sobre os valores Gold
        # compostos (decisões legadas + campos corrigidos), não copiada do status
        # isolado da avaliação, que pode divergir quando uma decisão legada
        # complementa um campo que não foi alterado diretamente.
        direct_assessment = assessments_by_client.get(client.pk)
        pending_states = []
        for pending in pending_by_client.get(client.pk, []):
            state = (
                "aprovada"
                if pending.pk in applied
                else "rejeitada"
                if pending.pk in rejected
                else "inaplicavel"
                if pending.pk in invalid
                else "aberta"
            )
            pending_states.append({"id": str(pending.pk), "situacao": state})
            if state in {"aberta", "inaplicavel"}:
                issues.append(
                    _issue(
                        "revisao",
                        "GOLD_DECISAO_INAPLICAVEL"
                        if state == "inaplicavel"
                        else "GOLD_PENDENCIA_ABERTA",
                        "erro" if state == "inaplicavel" else "alerta",
                        "A revisão não possui uma decisão aplicável neste recorte.",
                        "gold",
                        pending.pk,
                    )
                )
        issues.sort(
            key=lambda item: (
                item["campo"],
                item["codigo"],
                item["origem"],
                item["referencia_id"] or "",
            )
        )
        reasons = [item for item in issues if item["bloqueante"]]
        records.append(
            {
                "cliente_id": client.pk,
                "registro_bruto_id": client.registro_bruto_id,
                "numero_linha": client.registro_bruto.numero_linha,
                "execucao_id": str(execution.pk),
                "valores_snapshot": review._snapshot(client),
                "valores_efetivos": effective,
                "status_cnpj": local_row.values["status_cnpj"],
                "status_cep": postal_status or local_row.values["status_cep"],
                "elegivel": not reasons,
                "motivos_nao_elegibilidade": reasons,
                "ocorrencias": issues,
                "pendencias": pending_states,
                "decisoes_aplicadas": [str(item.pk) for item in client_approved],
                "decisoes_rejeitadas": [str(item.pk) for item in client_rejected],
                "revisao_direta_id": str(latest_direct_revision[client.pk].pk)
                if client.pk in latest_direct_revision
                else None,
                "avaliacao_direta_id": str(direct_assessment.pk) if direct_assessment else None,
                "situacao_revisao_direta": direct_assessment.situacao
                if direct_assessment
                else None,
            }
        )
    blockers = Counter(
        code
        for record in records
        for code in {item["codigo"] for item in record["motivos_nao_elegibilidade"]}
    )
    indicators = {
        "total_registros": len(records),
        "elegiveis": sum(item["elegivel"] for item in records),
        "nao_elegiveis": sum(not item["elegivel"] for item in records),
        "registros_com_erros": sum(
            any(issue["severidade"] == "erro" for issue in item["ocorrencias"]) for item in records
        ),
        "registros_com_alertas": sum(
            any(issue["severidade"] == "alerta" for issue in item["ocorrencias"])
            for item in records
        ),
        "pendencias_abertas": sum(
            state["situacao"] == "aberta" for item in records for state in item["pendencias"]
        ),
        "decisoes_consideradas": len(decisions),
        "decisoes_aprovadas_aplicadas": len(applied),
        "decisoes_rejeitadas": len(rejected),
        "decisoes_inaplicaveis": len(invalid),
        "registros_bloqueados_por_codigo": dict(sorted(blockers.items())),
    }
    result = {
        "execucao_id": str(execution.pk),
        "execucao_origem_id": str(execution.execucao_origem_id),
        "arquivo_id": str(execution.arquivo_id),
        "versao_politica": POLICY_VERSION,
        "referencia": reference,
        "registros": records,
        "indicadores": indicators,
    }
    result["sha256_projecao"] = _digest(result)
    return result
