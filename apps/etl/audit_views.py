"""Histórico autenticado, somente leitura e com escopo independente do Admin."""

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .forms import AuditHistoryFilterForm
from .models import ExecucaoETL
from .services.audit_history import (
    PAGE_SIZE,
    can_view_all_audit,
    event_rows,
    filter_history,
    record_row,
    visible_events,
    visible_executions,
)


def _page_links(request, page, parameter):
    def link(number):
        params = request.GET.copy()
        params[parameter] = str(number)
        return "?" + params.urlencode()

    return {
        "previous": link(page.previous_page_number()) if page.has_previous() else "",
        "next": link(page.next_page_number()) if page.has_next() else "",
    }


@login_required
@never_cache
@require_GET
def audit_history(request):
    form = AuditHistoryFilterForm(request.GET, user=request.user)
    events = visible_events(request.user)
    executions = visible_executions(request.user)
    valid = form.is_valid()
    if valid:
        events, executions = filter_history(events, executions, form.cleaned_data)
    else:
        events, executions = events.none(), executions.none()
    events_page = Paginator(events.order_by("-criado_em", "-pk"), PAGE_SIZE).get_page(
        request.GET.get("page")
    )
    execution_page = Paginator(executions.order_by("-iniciado_em", "-pk"), PAGE_SIZE).get_page(
        request.GET.get("exec_page")
    )
    return render(
        request,
        "etl/audit_history.html",
        {
            "form": form,
            "filters_valid": valid,
            "page_obj": events_page,
            "events_page": events_page,
            "execution_page": execution_page,
            "event_rows": event_rows(events_page, request.user),
            "event_links": _page_links(request, events_page, "page"),
            "execution_links": _page_links(request, execution_page, "exec_page"),
            "can_view_all": can_view_all_audit(request.user),
        },
    )


@login_required
@never_cache
@require_GET
def audit_execution(request, pk):
    execution = get_object_or_404(visible_executions(request.user), pk=pk)
    is_treatment = execution.tipo == ExecucaoETL.Tipo.TRATAMENTO
    records = (
        execution.clientes_tratados.select_related("registro_bruto", "consulta_cep")
        .filter(
            registro_bruto__execucao_id=execution.execucao_origem_id,
            registro_bruto__execucao__arquivo_id=execution.arquivo_id,
        )
        .prefetch_related("alteracoes", "validacoes")
        .order_by("registro_bruto__numero_linha", "pk")
        if is_treatment
        else execution.registros.order_by("numero_linha", "pk")
    )
    client = request.GET.get("cliente", "")
    if client:
        records = records.filter(
            Q(id_cliente=client) if is_treatment else Q(dados_originais__id_cliente=client)
        )
    records_page = Paginator(records, PAGE_SIZE).get_page(request.GET.get("page"))
    events = visible_events(request.user).filter(execucao=execution)
    events_page = Paginator(events.order_by("-criado_em", "-pk"), PAGE_SIZE).get_page(
        request.GET.get("event_page")
    )
    request_event = (
        events.filter(usuario_iniciador__isnull=False).order_by("criado_em", "pk").first()
    )
    origin_event = events.filter(evento_origem__isnull=False).order_by("criado_em", "pk").first()
    visible_origin = (
        visible_events(request.user).filter(pk=origin_event.evento_origem_id).first()
        if origin_event
        else None
    )
    source_execution = (
        visible_executions(request.user)
        .filter(
            pk=execution.execucao_origem_id,
            arquivo_id=execution.arquivo_id,
        )
        .first()
        if execution.execucao_origem_id
        else None
    )
    return render(
        request,
        "etl/audit_execution.html",
        {
            "execucao": execution,
            "metricas": execution.metricas,
            "page_obj": records_page,
            "record_rows": [
                record_row(record, is_treatment=is_treatment) for record in records_page
            ],
            "events_page": events_page,
            "event_rows": event_rows(events_page, request.user),
            "record_links": _page_links(request, records_page, "page"),
            "event_links": _page_links(request, events_page, "event_page"),
            "is_treatment": is_treatment,
            "requester": request_event.usuario_iniciador if request_event else None,
            "origin_event": visible_origin,
            "source_execution": source_execution,
            "has_events": events.exists(),
            "client_filter": client,
            "can_view_all": can_view_all_audit(request.user),
        },
    )
