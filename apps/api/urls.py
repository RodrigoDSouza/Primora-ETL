from django.urls import path

from .views.execucoes import ExecucaoDetailView, ExecucaoListView
from .views.health import HealthView
from .views.importacoes import ImportacaoDetailView, ImportacaoListView
from .views.revisao import (
    DecisaoCreateView,
    ExecucaoPendenciaListView,
    PendenciaDetailView,
    PropostaCreateView,
)

app_name = "api"

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("importacoes/", ImportacaoListView.as_view(), name="importacao-list"),
    path("importacoes/<str:pk>/", ImportacaoDetailView.as_view(), name="importacao-detail"),
    path("execucoes/", ExecucaoListView.as_view(), name="execucao-list"),
    path("execucoes/<str:pk>/", ExecucaoDetailView.as_view(), name="execucao-detail"),
    path(
        "execucoes/<str:pk>/pendencias/",
        ExecucaoPendenciaListView.as_view(),
        name="execucao-pendencias",
    ),
    path("pendencias/<str:pk>/", PendenciaDetailView.as_view(), name="pendencia-detail"),
    path(
        "validacoes/<str:pk>/propostas/", PropostaCreateView.as_view(), name="validacao-propostas"
    ),
    path("pendencias/<str:pk>/decisoes/", DecisaoCreateView.as_view(), name="pendencia-decisoes"),
]
