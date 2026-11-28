"""Indicadores consolidados da etapa Carga, derivados dos snapshots persistidos."""

from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, F, Q

from apps.etl.models import ClienteTratado, ExecucaoETL, PendenciaRevisao, ResultadoValidacao

ERRORS = {
    "execucao_indisponivel": "Execução indisponível para este proprietário.",
    "estado_incompativel": "O resumo exige um snapshot de tratamento concluído.",
}


def build_load_summary(*, execucao_id, user):
    """Resume apenas dados persistidos de uma execução de tratamento do proprietário."""
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        raise PermissionDenied
    try:
        identifier = UUID(str(execucao_id))
    except (ValueError, TypeError, AttributeError):
        raise ValidationError(ERRORS["execucao_indisponivel"], code="execucao_indisponivel") from None

    execution = (
        ExecucaoETL.objects.filter(pk=identifier, arquivo__usuario=user)
        .values(
            "id",
            "tipo",
            "status",
            "arquivo_id",
            "usuario_id",
            "execucao_origem_id",
            "execucao_origem__arquivo_id",
            "execucao_origem__usuario_id",
            "execucao_origem__tipo",
            "execucao_origem__status",
        )
        .first()
    )
    if execution is None:
        raise ValidationError(ERRORS["execucao_indisponivel"], code="execucao_indisponivel")
    if (
        execution["tipo"] != ExecucaoETL.Tipo.TRATAMENTO
        or execution["status"] not in (
            ExecucaoETL.Status.CONCLUIDO,
            ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS,
        )
        or execution["execucao_origem_id"] is None
        or execution["usuario_id"] != user.pk
        or execution["execucao_origem__arquivo_id"] != execution["arquivo_id"]
        or execution["execucao_origem__usuario_id"] != user.pk
        or execution["execucao_origem__tipo"] != ExecucaoETL.Tipo.IMPORTACAO
        or execution["execucao_origem__status"] != ExecucaoETL.Status.CONCLUIDO
    ):
        raise ValidationError(ERRORS["estado_incompativel"], code="estado_incompativel")

    treated = ClienteTratado.objects.filter(
        execucao_id=identifier,
        execucao__arquivo__usuario=user,
        registro_bruto__execucao_id=execution["execucao_origem_id"],
        registro_bruto__execucao__arquivo_id=execution["arquivo_id"],
    )
    validations = ResultadoValidacao.objects.filter(
        execucao_id=identifier,
        cliente__execucao_id=identifier,
        cliente__registro_bruto__execucao_id=execution["execucao_origem_id"],
    )
    validation_counts = validations.aggregate(
        ocorrencias_erro=Count("pk", filter=Q(severidade=ResultadoValidacao.Severidade.ERRO)),
        registros_com_erro=Count(
            "cliente_id", distinct=True, filter=Q(severidade=ResultadoValidacao.Severidade.ERRO)
        ),
        ocorrencias_alerta=Count("pk", filter=Q(severidade=ResultadoValidacao.Severidade.ALERTA)),
        registros_com_alerta=Count(
            "cliente_id", distinct=True, filter=Q(severidade=ResultadoValidacao.Severidade.ALERTA)
        ),
    )

    pendencies = PendenciaRevisao.objects.filter(
        execucao_id=identifier,
        execucao__arquivo__usuario=user,
        cliente__execucao_id=F("execucao_id"),
        cliente__registro_bruto_id=F("registro_bruto_id"),
        validacao_origem__cliente_id=F("cliente_id"),
        validacao_origem__execucao_id=F("execucao_id"),
        registro_bruto__execucao_id=F("execucao__execucao_origem_id"),
        registro_bruto__execucao__arquivo_id=F("execucao__arquivo_id"),
    ).filter(Q(consulta_cep__isnull=True) | Q(consulta_cep__execucao_id=F("execucao_id")))

    pending_counts = pendencies.aggregate(
        total=Count("pk"),
        abertas=Count("pk", filter=Q(situacao=PendenciaRevisao.Situacao.ABERTA)),
        aprovadas=Count("pk", filter=Q(situacao=PendenciaRevisao.Situacao.APROVADA)),
        rejeitadas=Count("pk", filter=Q(situacao=PendenciaRevisao.Situacao.REJEITADA)),
    )
    return {
        "execucao_id": str(identifier),
        "status_execucao": execution["status"],
        "dados_tratados": {"total": treated.count()},
        "alertas": {
            "ocorrencias": validation_counts["ocorrencias_alerta"],
            "registros_afetados": validation_counts["registros_com_alerta"],
            "erros": {
                "ocorrencias": validation_counts["ocorrencias_erro"],
                "registros_afetados": validation_counts["registros_com_erro"],
            },
        },
        "pendencias": pending_counts,
    }
