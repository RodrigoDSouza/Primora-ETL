"""Endpoint de leitura do resumo da etapa Carga."""

from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.etl.services.load_summary import build_load_summary


class LoadSummaryCountsSerializer(serializers.Serializer):
    ocorrencias = serializers.IntegerField()
    registros_afetados = serializers.IntegerField()


class LoadSummaryAlertsSerializer(LoadSummaryCountsSerializer):
    erros = LoadSummaryCountsSerializer()


class LoadSummarySerializer(serializers.Serializer):
    execucao_id = serializers.UUIDField()
    status_execucao = serializers.CharField()
    dados_tratados = serializers.DictField(child=serializers.IntegerField())
    alertas = LoadSummaryAlertsSerializer()
    pendencias = serializers.DictField(child=serializers.IntegerField())


class ExecucaoCargaResumoView(APIView):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "head", "options"]

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    @extend_schema(
        operation_id="execucao_carga_resumo_retrieve",
        tags=["Processamento ETL"],
        responses={200: LoadSummarySerializer},
    )
    def get(self, request, pk):
        try:
            result = build_load_summary(execucao_id=pk, user=request.user)
        except PermissionDenied:
            raise
        except DjangoValidationError as exc:
            if getattr(exc, "code", None) == "execucao_indisponivel":
                raise NotFound() from None
            raise ValidationError({"detail": exc.messages}) from None
        return Response(result)
