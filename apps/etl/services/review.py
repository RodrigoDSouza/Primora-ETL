"""Núcleo de revisão: propostas e decisões aditivas, sem escrita nos snapshots.

Não é uma projeção Gold. Os valores efetivos internos servem apenas para validar
decisões subsequentes e detectar propostas obsoletas no mesmo cliente/snapshot.
"""

from datetime import date, datetime

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.etl.models import (
    ClienteTratado,
    DecisaoRevisao,
    EventoAuditoria,
    ExecucaoETL,
    PendenciaRevisao,
    ResultadoValidacao,
)

from . import normalization
from .audit import operation_context, record_event
from .cep_enrichment import RULE_VERSION as POSTAL_VERSION
from .readers import REQUIRED_COLUMNS, ImportValidationError
from .readers.base import validate_text

CONTRACT_VERSION = "5a.1"
COMPLETE = (ExecucaoETL.Status.CONCLUIDO, ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS)
POSTAL_CODES = {
    "BAIRRO_API_DIVERGENTE": "bairro_informado",
    "CEP_LOCALIDADE_DF_PENDENTE": "cidade",
    "CEP_CONFLITO_GEOGRAFICO": "cep",
}
MISSING_CODES = {
    "id_cliente": "ID_AUSENTE",
    "razao_social": "RAZAO_AUSENTE",
    "cnpj": "CNPJ_AUSENTE",
    "cep": "CEP_AUSENTE",
    "uf": "UF_AUSENTE",
    "cidade": "CIDADE_AUSENTE",
    "bairro_informado": "BAIRRO_AUSENTE",
    "data_cadastro": "DATA_AUSENTE",
}
CORRECTION_CODES = {
    "cnpj": {
        "CNPJ_ESTRUTURA_INVALIDA",
        "CNPJ_EXCEDE_LIMITE",
        "CNPJ_SEQUENCIA_REPETIDA",
        "CNPJ_VERIFICADOR_INVALIDO",
    },
    "telefone": {
        "TELEFONE_FORMATO_INVALIDO",
        "TELEFONE_DDD_OU_TAMANHO",
        "TELEFONE_INVALIDO",
    },
    "email": {"EMAIL_SINTAXE_INVALIDA"},
    "cep": {"CEP_FORMATO_INVALIDO"},
    "uf": {"UF_INVALIDA"},
    "data_cadastro": {
        "DATA_INVALIDA",
        "DATA_AMBIGUA",
        "DATA_FORMATO_NAO_SUPORTADO",
    },
}


class ReviewConflict(ValidationError):
    """Decisão terminal diferente ou proposta cujo contexto já mudou."""


def _human(user):
    context = operation_context(user)
    if not user.is_active:
        raise PermissionDenied
    return context


def _json(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def _snapshot(cliente):
    return {
        field: _json(getattr(cliente, field)) for field in (*REQUIRED_COLUMNS, "bairro_agrupamento")
    }


def _effective(cliente):
    values = _snapshot(cliente)
    for decision in DecisaoRevisao.objects.filter(
        pendencia__cliente=cliente, resultado=DecisaoRevisao.Resultado.APROVADA
    ).order_by("decidido_em", "pk"):
        values.update(decision.valores_aprovados)
    return values


def _coherent(cliente, validation):
    execution = cliente.execucao
    if (
        execution.tipo != ExecucaoETL.Tipo.TRATAMENTO
        or validation.cliente_id != cliente.pk
        or validation.execucao_id != execution.pk
        or cliente.registro_bruto.execucao_id != execution.execucao_origem_id
        or cliente.registro_bruto.execucao.arquivo_id != execution.arquivo_id
    ):
        raise ValidationError("Evidência e snapshot incompatíveis.")
    return execution


def _proposal(values):
    if (
        not isinstance(values, dict)
        or not values
        or any(field not in REQUIRED_COLUMNS for field in values)
    ):
        raise ValidationError("Informe somente campos cadastrais permitidos.")
    for value in values.values():
        if not isinstance(value, str) or not value.strip() or len(value) > 10000:
            raise ValidationError(
                "A correção precisa conter texto não vazio de até 10000 caracteres."
            )
        try:
            validate_text(value)
        except ImportValidationError as exc:
            raise ValidationError(str(exc)) from exc
    return dict(sorted(values.items()))


def _validated(current, proposed):
    """Reutiliza regras locais, sem promover erro técnico a aprovação humana."""
    candidate = {field: current[field] for field in REQUIRED_COLUMNS}
    candidate.update(proposed)
    row = normalization.normalize_records([candidate])[0]
    affected = set(proposed)
    if affected & {"uf", "cidade", "bairro_informado"}:
        affected.add("bairro_informado")
    if any(issue.severity == "erro" and issue.field in affected for issue in row.issues):
        raise ValidationError("A proposta contém valor tecnicamente inválido.")
    approved = {field: _json(row.values[field]) for field in proposed}
    if any(value is None for value in approved.values()):
        raise ValidationError("A correção não pode produzir valor ausente.")
    if set(proposed) & {"uf", "cidade", "bairro_informado"}:
        approved["bairro_agrupamento"] = row.values["bairro_agrupamento"]
        # Uma mudança de contexto geográfico também pode normalizar o bairro.
        approved["bairro_informado"] = row.values["bairro_informado"]
    return approved, {
        "versao_regras": normalization.RULE_VERSION,
        "ocorrencias": [
            {"campo": issue.field, "codigo": issue.code, "severidade": issue.severity}
            for issue in row.issues
            if issue.field in affected
        ],
    }


def _is_correction_evidence(validation):
    """Return whether persisted ETL evidence authorizes correction of this field."""
    allowed_codes = CORRECTION_CODES.get(validation.campo, set())
    return (
        validation.codigo_regra in allowed_codes
        and validation.resultado == validation.codigo_regra
        and validation.severidade == ResultadoValidacao.Severidade.ERRO
    )


def _postal_proposal(validation):
    """Allowlist dos contratos já produzidos pelo enriquecimento, não de alertas."""
    cliente = validation.cliente
    _coherent(cliente, validation)
    details = validation.detalhes
    consultation = cliente.consulta_cep
    if (
        validation.codigo_regra not in POSTAL_CODES
        or validation.campo != POSTAL_CODES[validation.codigo_regra]
        or not isinstance(details, dict)
        or details.get("decisao") != "pendente_revisao"
        or details.get("versao_regra") != POSTAL_VERSION
        or consultation is None
        or consultation.execucao_id != cliente.execucao_id
        or consultation.cep != cliente.cep
        or consultation.resultado != "confirmado_api"
        or details.get("cep_consultado") != consultation.cep
        or details.get("resultado_consulta") != consultation.resultado
        or not consultation.tentativas
        or not isinstance(consultation.tentativas, list)
        or any(not isinstance(attempt, dict) for attempt in consultation.tentativas)
        or details.get("fontes") != [attempt.get("source") for attempt in consultation.tentativas]
        or details.get("horarios")
        != [attempt.get("queried_at") for attempt in consultation.tentativas]
    ):
        return None
    address = consultation.endereco
    if not isinstance(address, dict) or address.get("cep") != consultation.cep:
        return None
    expected = {key: address.get(key) for key in ("uf", "cidade", "bairro")}
    if not all(
        isinstance(expected[key], str) and expected[key].strip() for key in ("uf", "cidade")
    ):
        return None
    current = _snapshot(cliente)
    if validation.codigo_regra == "CEP_CONFLITO_GEOGRAFICO":
        conflicts = details.get("propostas")
        if not isinstance(conflicts, dict) or not conflicts or set(conflicts) - {"uf", "cidade"}:
            return None
        proposed = {}
        for field, pair in conflicts.items():
            if (
                not isinstance(pair, dict)
                or pair.get("valor_atual") != current[field]
                or pair.get("valor_proposto") != expected[field]
            ):
                return None
            proposed[field] = pair["valor_proposto"]
    else:
        field = validation.campo
        if details.get("valor_atual") != current[field]:
            return None
        if field == "cidade":
            expected_value = expected["cidade"]
        else:
            if not isinstance(expected["bairro"], str) or not expected["bairro"].strip():
                return None
            postal_row = {
                **current,
                "uf": expected["uf"],
                "cidade": expected["cidade"],
                "bairro_informado": expected["bairro"],
            }
            expected_value = normalization.normalize_records([postal_row])[0].values[field]
        if details.get("valor_proposto") != expected_value:
            return None
        proposed = {field: expected_value}
    try:
        proposed = _proposal(proposed)
        approved, _ = _validated(current, proposed)
    except (ValidationError, ValueError):
        return None
    if all(current[field] == value for field, value in approved.items()):
        return None
    return proposed


def _create_postal_pending(validations):
    """Somente o processamento chama isto, dentro do savepoint do novo snapshot.

    Não faz backfill, não consulta rede e não cria eventos históricos artificiais.
    """
    for validation in validations:
        if validation.codigo_regra not in POSTAL_CODES:
            continue
        proposed = _postal_proposal(validation)
        if proposed is None:
            continue
        PendenciaRevisao.objects.create(
            execucao=validation.execucao,
            cliente=validation.cliente,
            registro_bruto=validation.cliente.registro_bruto,
            validacao_origem=validation,
            consulta_cep=validation.cliente.consulta_cep,
            origem=PendenciaRevisao.Origem.POSTAL,
            campos=sorted(proposed),
            valores_anteriores=_snapshot(validation.cliente),
            valores_propostos=proposed,
            versao_contrato=CONTRACT_VERSION,
        )


@transaction.atomic
def propose_correction(*, validacao_id, user, valores_propostos):
    """Propõe texto explícito para campo ausente com validação *_AUSENTE.

    Uma proposta por evidência; repetição idêntica retorna a mesma pendência.
    """
    _human(user)
    validation = ResultadoValidacao.objects.select_related(
        "cliente__execucao__arquivo", "cliente__registro_bruto__execucao"
    ).get(pk=validacao_id)
    if validation.cliente.execucao.arquivo.usuario_id != user.pk:
        raise PermissionDenied
    cliente = ClienteTratado.objects.select_for_update().get(pk=validation.cliente_id)
    execution = _coherent(cliente, validation)
    if execution.status not in COMPLETE:
        raise ValidationError("Somente snapshots concluídos podem ser revisados.")
    proposed = _proposal(valores_propostos)
    existing = PendenciaRevisao.objects.filter(validacao_origem=validation).first()
    if existing:
        if (
            existing.origem == PendenciaRevisao.Origem.USUARIO
            and existing.valores_propostos == proposed
        ):
            return existing
        raise ReviewConflict("Esta evidência já possui outra proposta.")
    if PendenciaRevisao.objects.filter(
        cliente=validation.cliente,
        campos__contains=[validation.campo],
    ).exists():
        raise ReviewConflict("Este campo ja possui uma proposta vinculada ao snapshot.")
    current = _effective(cliente)
    if (
        set(proposed) != {validation.campo}
        or (
            validation.codigo_regra != MISSING_CODES.get(validation.campo)
            and not _is_correction_evidence(validation)
        )
        or (
            validation.codigo_regra == MISSING_CODES.get(validation.campo)
            and current.get(validation.campo) not in (None, "")
        )
    ):
        raise ValidationError("A validação não é elegível para corrigir esse campo nesse estado.")
    if validation.codigo_regra in CORRECTION_CODES.get(validation.campo, set()) and current.get(
        validation.campo
    ) != _snapshot(cliente).get(validation.campo):
        raise ReviewConflict("O valor efetivo mudou desde a validaÃ§Ã£o original.")
    _validated(current, proposed)
    return PendenciaRevisao.objects.create(
        execucao=execution,
        cliente=cliente,
        registro_bruto=cliente.registro_bruto,
        validacao_origem=validation,
        origem=PendenciaRevisao.Origem.USUARIO,
        campos=sorted(proposed),
        valores_anteriores=current,
        valores_propostos=proposed,
        proposta_por=user,
        versao_contrato=CONTRACT_VERSION,
    )


@transaction.atomic
def decide_pending(*, pendencia_id, user, resultado, justificativa):
    """Decide uma proposta imutável; conflitos levantam ReviewConflict.

    Não recebe autor/valores aprovados do cliente HTTP. Retorna DecisaoRevisao.
    """
    context = _human(user)
    pending = PendenciaRevisao.objects.select_related("execucao__arquivo").get(pk=pendencia_id)
    if pending.execucao.arquivo.usuario_id != user.pk:
        raise PermissionDenied
    # Ordem única de locks para propostas/decisões, inclusive entre pendências distintas.
    cliente = ClienteTratado.objects.select_for_update().get(pk=pending.cliente_id)
    pending = PendenciaRevisao.objects.select_for_update().get(pk=pending.pk)
    execution = _coherent(cliente, pending.validacao_origem)
    if (
        execution.status not in COMPLETE
        or pending.execucao_id != execution.pk
        or pending.registro_bruto_id != cliente.registro_bruto_id
        or pending.consulta_cep_id not in (None, cliente.consulta_cep_id)
        or pending.versao_contrato != CONTRACT_VERSION
    ):
        raise ValidationError("Pendência incompatível com o snapshot concluído.")
    if resultado not in DecisaoRevisao.Resultado.values:
        raise ValidationError("Escolha aprovação ou rejeição.")
    if not isinstance(justificativa, str) or not justificativa.strip() or len(justificativa) > 2000:
        raise ValidationError("Informe justificativa de até 2000 caracteres.")
    justificativa = justificativa.strip()
    try:
        validate_text(justificativa)
    except ImportValidationError as exc:
        raise ValidationError(str(exc)) from exc
    previous = DecisaoRevisao.objects.filter(pendencia=pending).first()
    if previous:
        if (
            previous.usuario_id == user.pk
            and previous.resultado == resultado
            and previous.justificativa == justificativa
            and pending.situacao == resultado
        ):
            return previous
        raise ReviewConflict("A pendência já possui uma decisão diferente.")
    if pending.situacao != PendenciaRevisao.Situacao.ABERTA:
        raise ReviewConflict("A pendência não está aberta.")
    proposed = _proposal(pending.valores_propostos)
    if pending.campos != sorted(proposed):
        raise ValidationError("Campos e proposta incompatíveis.")
    if pending.origem == PendenciaRevisao.Origem.POSTAL:
        if (
            pending.proposta_por_id is not None
            or pending.consulta_cep_id != cliente.consulta_cep_id
            or proposed != _postal_proposal(pending.validacao_origem)
        ):
            raise ValidationError("Proposta postal sem evidência suficiente.")
    elif pending.origem == PendenciaRevisao.Origem.USUARIO:
        validation = pending.validacao_origem
        missing = validation.codigo_regra == MISSING_CODES.get(validation.campo)
        incorrect = _is_correction_evidence(validation)
        if (
            pending.proposta_por_id != user.pk
            or set(proposed) != {validation.campo}
            or not (missing or incorrect)
            or (missing and pending.valores_anteriores.get(validation.campo) not in (None, ""))
            or (
                incorrect
                and pending.valores_anteriores.get(validation.campo)
                != _snapshot(cliente).get(validation.campo)
            )
        ):
            raise ValidationError("Proposta de correção incompatível com a ausência.")
    else:
        raise ValidationError("Origem da proposta inválida.")
    current = _effective(cliente)
    context_fields = set(proposed)
    if context_fields & {"uf", "cidade", "bairro_informado"}:
        context_fields.update({"uf", "cidade", "bairro_informado", "bairro_agrupamento", "cep"})
    if resultado == DecisaoRevisao.Resultado.APROVADA and any(
        current[field] != pending.valores_anteriores.get(field) for field in context_fields
    ):
        raise ReviewConflict("O contexto mudou após a proposta; não é seguro aprová-la.")
    approved, validation_result = ({}, {})
    if resultado == DecisaoRevisao.Resultado.APROVADA:
        approved, validation_result = _validated(current, proposed)
    before = {field: current[field] for field in set(proposed) | set(approved)}
    parent = execution.eventos_auditoria.filter(
        operacao=EventoAuditoria.Operacao.TRATAMENTO_CONCLUIDO
    ).first()
    event = record_event(
        operacao=(
            EventoAuditoria.Operacao.CORRECAO_APROVADA
            if resultado == DecisaoRevisao.Resultado.APROVADA
            else EventoAuditoria.Operacao.CORRECAO_REJEITADA
        ),
        context=context,
        usuario_decisor=user,
        execucao=execution,
        resultado=EventoAuditoria.Resultado.SUCESSO,
        evento_origem=parent,
        entidade="cliente_tratado",
        registro_id=str(cliente.pk),
        codigo_regra="REVISAO_HUMANA",
        versao_regra=CONTRACT_VERSION,
    )
    decision = DecisaoRevisao.objects.create(
        pendencia=pending,
        usuario=user,
        resultado=resultado,
        justificativa=justificativa,
        valores_anteriores=before,
        valores_aprovados=approved,
        validacao_aprovacao=validation_result,
        versao_regras=normalization.RULE_VERSION,
        evento=event,
    )
    pending.situacao = resultado
    pending.save(update_fields=["situacao"])
    return decision
