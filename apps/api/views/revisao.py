"""Adaptadores REST de revisão; nenhuma regra cadastral ou decisão é duplicada."""

from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.parsers import StrictJSONParser
from apps.api.permissions import IsResourceOwner
from apps.api.serializers.revisao import (
    DecisaoInputSerializer,
    DecisaoSerializer,
    PendenciaFilterSerializer,
    PendenciaSerializer,
    PropostaInputSerializer,
)
from apps.etl.models import ExecucaoETL, PendenciaRevisao, ResultadoValidacao
from apps.etl.services import review


class ReviewConflictResponse(APIException):
    status_code = 409
    default_code = "conflito_revisao"


def _uuid(value):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise NotFound() from None


def owned_pending(user):
    # Escopo também nas relações: não expor evidência de outro snapshot/dono
    # caso uma escrita privilegiada fora dos serviços produza vínculos incoerentes.
    return (
        PendenciaRevisao.objects.filter(
            execucao__arquivo__usuario=user,
            cliente__execucao_id=F("execucao_id"),
            cliente__registro_bruto_id=F("registro_bruto_id"),
            validacao_origem__cliente_id=F("cliente_id"),
            validacao_origem__execucao_id=F("execucao_id"),
            registro_bruto__execucao_id=F("execucao__execucao_origem_id"),
            registro_bruto__execucao__arquivo_id=F("execucao__arquivo_id"),
        )
        .filter(Q(consulta_cep__isnull=True) | Q(consulta_cep__execucao_id=F("execucao_id")))
        .select_related("execucao__arquivo", "validacao_origem", "proposta_por", "decisao__usuario")
    )


class ReviewMixin:
    permission_classes = [IsAuthenticated, IsResourceOwner]
    parser_classes = [StrictJSONParser]

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def handle_exception(self, exc):
        if isinstance(exc, review.ReviewConflict):
            exc = ReviewConflictResponse({"detail": exc.messages[0], "code": "conflito_revisao"})
        elif isinstance(exc, DjangoValidationError):
            exc = ValidationError({"non_field_errors": exc.messages})
        elif isinstance(exc, (PendenciaRevisao.DoesNotExist, ResultadoValidacao.DoesNotExist)):
            exc = NotFound()
        return super().handle_exception(exc)

    def pending(self):
        pending = get_object_or_404(owned_pending(self.request.user), pk=_uuid(self.kwargs["pk"]))
        self.check_object_permissions(self.request, pending)
        return pending


class ExecucaoPendenciaListView(ReviewMixin, generics.ListAPIView):
    http_method_names = ["get", "head", "options"]
    serializer_class = PendenciaSerializer

    def get_queryset(self):
        execution = get_object_or_404(
            ExecucaoETL.objects.filter(arquivo__usuario=self.request.user),
            pk=_uuid(self.kwargs["pk"]),
        )
        self.check_object_permissions(self.request, execution)
        params = self.request.query_params
        if any(len(params.getlist(key)) != 1 for key in params):
            raise ValidationError({"non_field_errors": ["Filtros não podem ser repetidos."]})
        filters = PendenciaFilterSerializer(data=params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        query = owned_pending(self.request.user).filter(execucao=execution)
        for field in ("situacao", "origem"):
            if field in values:
                query = query.filter(**{field: values[field]})
        if "campo" in values:
            query = query.filter(campos__contains=[values["campo"]])
        return query.order_by("criado_em", "pk")


class PendenciaDetailView(ReviewMixin, APIView):
    http_method_names = ["get", "head", "options"]

    def get(self, request, pk):
        return Response(PendenciaSerializer(self.pending()).data)


class PropostaCreateView(ReviewMixin, APIView):
    http_method_names = ["post", "options"]

    def post(self, request, pk):
        try:
            validation_id = int(pk)
            if not str(pk).isascii() or not str(pk).isdigit() or not 0 < validation_id < 2**63:
                raise ValueError
        except (ValueError, TypeError):
            raise NotFound() from None
        validation = get_object_or_404(
            ResultadoValidacao.objects.filter(
                execucao__arquivo__usuario=request.user,
                cliente__execucao_id=F("execucao_id"),
                cliente__registro_bruto__execucao_id=F("execucao__execucao_origem_id"),
                cliente__registro_bruto__execucao__arquivo_id=F("execucao__arquivo_id"),
            ).select_related("execucao__arquivo"),
            pk=validation_id,
        )
        self.check_object_permissions(request, validation)
        serializer = PropostaInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pending = review.propose_correction(
            validacao_id=validation.pk, user=request.user, **serializer.validated_data
        )
        # A mesma resposta/status vale para criação e replay, sem inferir por precheck.
        return Response(PendenciaSerializer(owned_pending(request.user).get(pk=pending.pk)).data)


class DecisaoCreateView(ReviewMixin, APIView):
    http_method_names = ["post", "options"]

    def post(self, request, pk):
        pending = self.pending()
        serializer = DecisaoInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = review.decide_pending(
            pendencia_id=pending.pk, user=request.user, **serializer.validated_data
        )
        return Response(DecisaoSerializer(decision).data)
