"""Indicadores consolidados da etapa Carga, derivados dos snapshots persistidos."""

from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Case, CharField, Count, Exists, F, OuterRef, Q, Subquery, Value, When

from apps.etl.models import (
    AvaliacaoRegistro,
    ClienteTratado,
    ExecucaoETL,
    PendenciaRevisao,
    ResultadoValidacao,
    RevisaoRegistro,
)

ERRORS = {
    "execucao_indisponivel": "Execução indisponível para este proprietário.",
    "estado_incompativel": "O resumo exige um snapshot de tratamento concluído.",
}


def build_load_summary(*, execucao_id, user):
    """Resume o snapshot e a situação atual de cada registro da Carga."""
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        raise PermissionDenied
    try:
        identifier = UUID(str(execucao_id))
    except (ValueError, TypeError, AttributeError):
        raise ValidationError(
            ERRORS["execucao_indisponivel"], code="execucao_indisponivel"
        ) from None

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
        or execution["status"]
        not in (ExecucaoETL.Status.CONCLUIDO, ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS)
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

    latest_revision = RevisaoRegistro.objects.filter(
        execucao_id=identifier, cliente_id=OuterRef("pk")
    ).order_by("-versao", "-criado_em", "-pk")
    latest_assessment = AvaliacaoRegistro.objects.filter(
        execucao_id=identifier, cliente_id=OuterRef("pk")
    ).order_by("-criado_em", "-pk")
    has_original_error = ResultadoValidacao.objects.filter(
        execucao_id=identifier,
        cliente_id=OuterRef("pk"),
        severidade=ResultadoValidacao.Severidade.ERRO,
    )
    classified = treated.annotate(
        resumo_ultima_revisao_id=Subquery(latest_revision.values("pk")[:1]),
        resumo_avaliacao_revisao_id=Subquery(latest_assessment.values("revisao_id")[:1]),
        resumo_avaliacao_situacao=Subquery(latest_assessment.values("situacao")[:1]),
        resumo_tem_erro_original=Exists(has_original_error),
    ).annotate(
        situacao_carga=Case(
            When(
                Q(resumo_ultima_revisao_id__isnull=False)
                & (
                    Q(resumo_avaliacao_revisao_id__isnull=True)
                    | ~Q(resumo_avaliacao_revisao_id=F("resumo_ultima_revisao_id"))
                ),
                then=Value("pendente"),
            ),
            When(
                resumo_avaliacao_situacao=AvaliacaoRegistro.Situacao.PENDENTE,
                then=Value("pendente"),
            ),
            When(
                resumo_avaliacao_situacao__in=(
                    AvaliacaoRegistro.Situacao.RESOLVIDO,
                    AvaliacaoRegistro.Situacao.RESOLVIDO_COM_ALERTAS,
                ),
                then=Value("resolvido"),
            ),
            When(resumo_tem_erro_original=True, then=Value("pendente")),
            default=Value("resolvido"),
            output_field=CharField(),
        )
    )
    record_counts = classified.aggregate(
        todos=Count("pk"),
        pendentes=Count("pk", filter=Q(situacao_carga="pendente")),
        resolvidos=Count("pk", filter=Q(situacao_carga="resolvido")),
    )

    # Compatibilidade temporária: clientes antigos ainda consomem os totais da fila legada.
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
    legacy_pending_counts = pendencies.aggregate(
        total=Count("pk"),
        abertas=Count("pk", filter=Q(situacao=PendenciaRevisao.Situacao.ABERTA)),
        aprovadas=Count("pk", filter=Q(situacao=PendenciaRevisao.Situacao.APROVADA)),
        rejeitadas=Count("pk", filter=Q(situacao=PendenciaRevisao.Situacao.REJEITADA)),
    )

    return {
        "execucao_id": str(identifier),
        "status_execucao": execution["status"],
        "dados_tratados": {"total": treated.count()},
        "registros": {
            "todos": record_counts["todos"],
            "pendentes": record_counts["pendentes"],
            "resolvidos": record_counts["resolvidos"],
        },
        "alertas": {
            "ocorrencias": validation_counts["ocorrencias_alerta"],
            "registros_afetados": validation_counts["registros_com_alerta"],
            "erros": {
                "ocorrencias": validation_counts["ocorrencias_erro"],
                "registros_afetados": validation_counts["registros_com_erro"],
            },
        },
        "pendencias": legacy_pending_counts,
    }
