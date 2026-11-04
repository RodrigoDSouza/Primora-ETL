from django.urls import path

from .views.execucoes import ExecucaoDetailView, ExecucaoListView
from .views.health import HealthView
from .views.importacoes import ImportacaoDetailView, ImportacaoListView

app_name = "api"

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("importacoes/", ImportacaoListView.as_view(), name="importacao-list"),
    path("importacoes/<str:pk>/", ImportacaoDetailView.as_view(), name="importacao-detail"),
    path("execucoes/", ExecucaoListView.as_view(), name="execucao-list"),
    path("execucoes/<str:pk>/", ExecucaoDetailView.as_view(), name="execucao-detail"),
]
