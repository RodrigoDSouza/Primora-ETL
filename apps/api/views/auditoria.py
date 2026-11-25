"""Read-only audit API: reuse the HTML history's authorization and filters."""

import re

from django import forms
from django.db.models import Exists, OuterRef
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated

from apps.api.pagination import ApiPagination
from apps.api.serializers.auditoria import EventoAuditoriaSerializer
from apps.etl.forms import AuditHistoryFilterForm
from apps.etl.services.audit_history import filter_history, visible_events, visible_executions

from .base import UUIDLookupMixin
from .execucoes import ExecucaoQuerysetMixin


class AuditReadOnlyMixin:
    http_method_names = ["get", "head", "options"]
    permission_classes = [IsAuthenticated]

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class PositivePageField(forms.IntegerField):
    def to_python(self, value):
        if value not in self.empty_values and not re.fullmatch(r"[0-9]+", str(value)):
            raise forms.ValidationError("Informe um número inteiro positivo.", code="invalid")
        return super().to_python(value)


class AuditApiFilterForm(AuditHistoryFilterForm):
    page = PositivePageField(required=False, min_value=1)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The validated actor is used only as an FK predicate, never rendered here.
        self.fields["usuario"].queryset = self.fields["usuario"].queryset.only("pk")


class AuditFilterMixin:
    pagination_class = ApiPagination

    def filtered_history(self):
        params = self.request.query_params
        form = AuditApiFilterForm(params, user=self.request.user)
        errors = {
            key: ["Parâmetro desconhecido ou repetido."]
            for key in params
            if key not in form.fields or len(params.getlist(key)) != 1
        }
        if not form.is_valid():
            errors.update({key: list(values) for key, values in form.errors.items()})
        if errors:
            raise ValidationError(errors)
        return filter_history(
            visible_events(self.request.user),
            visible_executions(self.request.user),
            form.cleaned_data,
        )


def public_events(events, user):
    # Keep the shared authorization predicates, replacing only its broad loading plan.
    return (
        events.select_related(None)
        .select_related("execucao", "usuario_iniciador", "usuario_decisor")
        .only(
            "id",
            "criado_em",
            "operacao",
            "origem",
            "resultado",
            "arquivo_id",
            "execucao_id",
            "evento_origem_id",
            "usuario_iniciador_id",
            "usuario_decisor_id",
            "execucao__id",
            "execucao__arquivo_id",
            "usuario_iniciador__id",
            "usuario_iniciador__username",
            "usuario_iniciador__first_name",
            "usuario_iniciador__last_name",
            "usuario_decisor__id",
            "usuario_decisor__username",
            "usuario_decisor__first_name",
            "usuario_decisor__last_name",
        )
        .annotate(
            api_origin_visible=Exists(visible_events(user).filter(pk=OuterRef("evento_origem_id")))
        )
        .order_by("-criado_em", "-pk")
    )


class AuditEventListView(AuditReadOnlyMixin, AuditFilterMixin, generics.ListAPIView):
    serializer_class = EventoAuditoriaSerializer

    def get_queryset(self):
        events, _ = self.filtered_history()
        return public_events(events, self.request.user)


class AuditEventDetailView(AuditReadOnlyMixin, UUIDLookupMixin, generics.RetrieveAPIView):
    serializer_class = EventoAuditoriaSerializer

    def get_queryset(self):
        if self.request.query_params:
            raise ValidationError({"detail": "Este endpoint não aceita parâmetros de consulta."})
        return public_events(visible_events(self.request.user), self.request.user)


class AuditExecutionListView(
    AuditReadOnlyMixin, AuditFilterMixin, ExecucaoQuerysetMixin, generics.ListAPIView
):
    def get_base_queryset(self):
        _, executions = self.filtered_history()
        return executions

    def get_identity_events(self):
        return (
            super()
            .get_identity_events()
            .only(
                "id",
                "execucao_id",
                "arquivo_id",
                "operacao",
                "origem",
                "usuario_iniciador_id",
                "usuario_iniciador__id",
                "usuario_iniciador__username",
                "usuario_iniciador__first_name",
                "usuario_iniciador__last_name",
            )
        )

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .only(
                "id",
                "arquivo_id",
                "tipo",
                "status",
                "iniciado_em",
                "finalizado_em",
                "total_linhas",
                "versao_regras",
                "arquivo__id",
                "arquivo__nome_original",
            )
        )
