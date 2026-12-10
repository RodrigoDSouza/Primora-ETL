"""Persistência versionada de correções diretas na etapa Carga.

A validação cadastral completa e a reavaliação das regras de lote serão
executadas pela próxima etapa. Por segurança, esta primeira entrega nunca
marca uma revisão como resolvida.
"""

from datetime import date, datetime

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.etl.models import (
    ClienteTratado,
    EventoAuditoria,
    ExecucaoETL,
    RevisaoRegistro,
)
from apps.etl.services.audit import operation_context, record_event
from apps.etl.services.normalization import RULE_VERSION
from apps.etl.services.readers import REQUIRED_COLUMNS, ImportValidationError
from apps.etl.services.readers.base import validate_text

EDITABLE_FIELDS = frozenset(REQUIRED_COLUMNS)
SNAPSHOT_FIELDS = (*REQUIRED_COLUMNS, "bairro_agrupamento")
SYSTEM_FIELDS = ("status_cnpj", "status_cep", "status_qualidade")
COMPLETE = (ExecucaoETL.Status.CONCLUIDO, ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS)


def _json_value(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def _snapshot(cliente):
    values = {
        field: _json_value(getattr(cliente, field)) for field in (*SNAPSHOT_FIELDS, *SYSTEM_FIELDS)
    }
    return values


def _validate_patch(values):
    if not isinstance(values, dict) or not values:
        raise ValidationError("Informe ao menos um campo para corrigir.")
    if set(values) - EDITABLE_FIELDS:
        raise ValidationError("A correção contém campos não editáveis ou derivados.")
    cleaned = {}
    for field, value in values.items():
        if value is None:
            raise ValidationError(
                {field: "O campo não pode ser enviado vazio. Informe um valor antes de salvar."}
            )
        if not isinstance(value, str):
            raise ValidationError({field: "O valor precisa ser texto."})
        if isinstance(value, str):
            if not value.strip():
                raise ValidationError(
                    {field: "O campo não pode ser enviado vazio. Informe um valor antes de salvar."}
                )
            if len(value) > 10000:
                raise ValidationError({field: "O valor excede 10000 caracteres."})
            try:
                validate_text(value)
            except ImportValidationError as exc:
                raise ValidationError({field: str(exc)}) from exc
        cleaned[field] = value
    return cleaned


@transaction.atomic
def registrar_correcao_direta(*, cliente_id, user, valores):
    """Registra uma nova versão de valores sem modificar o bruto ou o snapshot ETL.

    O retorno permanece em aguardando_validacao até a etapa de validação completa.
    Repetições idênticas são recusadas como operação sem alteração; uma nova
    versão só é criada quando ao menos um valor efetivo realmente muda.
    """
    context = operation_context(user)
    if not user.is_active:
        raise PermissionDenied

    cliente = (
        ClienteTratado.objects.select_for_update()
        .select_related(
            "execucao__arquivo",
            "registro_bruto__execucao",
        )
        .get(pk=cliente_id)
    )
    execution = cliente.execucao
    if (
        execution.tipo != ExecucaoETL.Tipo.TRATAMENTO
        or execution.status not in COMPLETE
        or execution.arquivo.usuario_id != user.pk
        or execution.usuario_id != user.pk
        or cliente.registro_bruto.execucao_id != execution.execucao_origem_id
        or cliente.registro_bruto.execucao.arquivo_id != execution.arquivo_id
    ):
        raise PermissionDenied

    patch = _validate_patch(valores)
    latest = (
        RevisaoRegistro.objects.filter(cliente=cliente).order_by("-versao", "-criado_em").first()
    )
    current = latest.valores_efetivos if latest else _snapshot(cliente)
    updated = {**current, **patch}
    changed = sorted(field for field in patch if current.get(field) != patch[field])
    if not changed:
        raise ValidationError("Os valores informados são iguais aos valores efetivos atuais.")

    version = (latest.versao if latest else 0) + 1
    event = record_event(
        operacao=EventoAuditoria.Operacao.CORRECAO_MANUAL,
        context=context,
        execucao=execution,
        resultado=EventoAuditoria.Resultado.SUCESSO,
        entidade="cliente_tratado",
        registro_id=str(cliente.pk),
        codigo_regra="REVISAO_DIRETA",
        versao_regra=RULE_VERSION,
    )
    try:
        return RevisaoRegistro.objects.create(
            cliente=cliente,
            execucao=execution,
            usuario=user,
            versao=version,
            valores_anteriores=current,
            valores_efetivos=updated,
            campos_alterados=changed,
            ocorrencias_validacao=[],
            situacao=RevisaoRegistro.Situacao.AGUARDANDO_VALIDACAO,
            versao_regras=RULE_VERSION,
            evento=event,
        )
    except IntegrityError:
        # A trava do cliente serializa versões; a constraint é a última defesa.
        raise ValidationError("Não foi possível registrar a versão da correção.") from None
