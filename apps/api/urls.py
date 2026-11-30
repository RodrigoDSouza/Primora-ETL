from django.urls import path

from apps.api.views.carga import ExecucaoCargaResumoView
from apps.api.views.carga_direta import (
    ExecucaoCargaDiretaRevalidarView,
    ExecucaoRegistroCargaDiretaDetailView,
    ExecucaoRegistrosCargaDiretaView,
    RegistroCargaDiretaCorrecaoView,
)
from apps.api.views.auditoria import (
    AuditEventDetailView,
    AuditEventListView,
    AuditExecutionListView,
)
from apps.api.views.auth import CsrfView, LoginView, LogoutView, MeView
from apps.api.views.execucoes import ExecucaoDetailView, ExecucaoListView
from apps.api.views.gold import ExecucaoExportView, ExecucaoGoldView
from apps.api.views.health import HealthView
from apps.api.views.importacao_claim import ImportacaoVincularTemporariaView
from apps.api.views.importacao_commands import (
    ImportacaoConfirmarView,
    ImportacaoPrevalidarView,
    ImportacaoPrevalidarTemporariaView,
    ImportacaoPreviewTemporariaView,
    ImportacaoPreviewView,
    ImportacaoUploadTemporarioView,
    ImportacaoUploadView,
)
from apps.api.views.importacoes import ImportacaoDetailView, ImportacaoListView
from apps.api.views.processamento import ExecucaoResultadosView, ImportacaoProcessarView
from apps.api.views.revisao import (
    DecisaoCreateView,
    ExecucaoPendenciaListView,
    PendenciaDetailView,
    PropostaCreateView,
)

app_name = "api"

urlpatterns = [
    path(
        "execucoes/<str:pk>/carga/revalidar/",
        ExecucaoCargaDiretaRevalidarView.as_view(),
        name="execucao-carga-direta-revalidar",
    ),
    path(
        "execucoes/<str:pk>/carga/registros/<int:cliente_id>/correcoes/",
        RegistroCargaDiretaCorrecaoView.as_view(),
        name="execucao-carga-registro-direto-correcao",
    ),
    path(
        "execucoes/<str:pk>/carga/registros/<int:cliente_id>/",
        ExecucaoRegistroCargaDiretaDetailView.as_view(),
        name="execucao-carga-registro-direto-detail",
    ),
    path(
        "execucoes/<str:pk>/carga/registros/",
        ExecucaoRegistrosCargaDiretaView.as_view(),
        name="execucao-carga-registros-diretos",
    ),
    path(
        "execucoes/<str:pk>/carga/resumo/",
        ExecucaoCargaResumoView.as_view(),
        name="execucao-carga-resumo",
    ),
    path("execucoes/<str:pk>/gold/", ExecucaoGoldView.as_view(), name="execucao-gold"),
    path(
        "execucoes/<str:pk>/exportacoes/", ExecucaoExportView.as_view(), name="execucao-exportacoes"
    ),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("auth/csrf/", CsrfView.as_view(), name="auth-csrf"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auditoria/eventos/", AuditEventListView.as_view(), name="auditoria-eventos"),
    path(
        "auditoria/eventos/<str:pk>/",
        AuditEventDetailView.as_view(),
        name="auditoria-evento-detail",
    ),
    path("auditoria/execucoes/", AuditExecutionListView.as_view(), name="auditoria-execucoes"),
    path(
        "importacoes/<str:pk>/processar/",
        ImportacaoProcessarView.as_view(),
        name="importacao-processar",
    ),
    path(
        "execucoes/<str:pk>/resultados/",
        ExecucaoResultadosView.as_view(),
        name="execucao-resultados",
    ),
    path("health/", HealthView.as_view(), name="health"),
    path(
        "importacoes/upload/",
        ImportacaoUploadView.as_view(),
        name="importacao-upload",
    ),
    path(
        "importacoes/<str:pk>/vincular-temporaria/",
        ImportacaoVincularTemporariaView.as_view(),
        name="importacao-vincular-temporaria",
    ),
    path(
        "importacoes/upload-temporario/",
        ImportacaoUploadTemporarioView.as_view(),
        name="importacao-upload-temporario",
    ),
    path(
        "importacoes/<str:pk>/prevalidar-temporaria/",
        ImportacaoPrevalidarTemporariaView.as_view(),
        name="importacao-prevalidar-temporaria",
    ),
    path(
        "importacoes/<str:pk>/previa-temporaria/",
        ImportacaoPreviewTemporariaView.as_view(),
        name="importacao-previa-temporaria",
    ),
    path(
        "importacoes/<str:pk>/prevalidar/",
        ImportacaoPrevalidarView.as_view(),
        name="importacao-prevalidar",
    ),
    path(
        "importacoes/<str:pk>/confirmar/",
        ImportacaoConfirmarView.as_view(),
        name="importacao-confirmar",
    ),
    path(
        "importacoes/<str:pk>/previa/",
        ImportacaoPreviewView.as_view(),
        name="importacao-previa",
    ),
    path("importacoes/", ImportacaoListView.as_view(), name="importacao-list"),
    path(
        "importacoes/<str:pk>/",
        ImportacaoDetailView.as_view(),
        name="importacao-detail",
    ),
    path("execucoes/", ExecucaoListView.as_view(), name="execucao-list"),
    path("execucoes/<str:pk>/", ExecucaoDetailView.as_view(), name="execucao-detail"),
    path(
        "execucoes/<str:pk>/pendencias/",
        ExecucaoPendenciaListView.as_view(),
        name="execucao-pendencias",
    ),
    path("pendencias/<str:pk>/", PendenciaDetailView.as_view(), name="pendencia-detail"),
    path(
        "validacoes/<str:pk>/propostas/",
        PropostaCreateView.as_view(),
        name="validacao-propostas",
    ),
    path(
        "pendencias/<str:pk>/decisoes/",
        DecisaoCreateView.as_view(),
        name="pendencia-decisoes",
    ),
]
