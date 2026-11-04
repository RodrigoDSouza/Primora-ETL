import logging
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import ProcessForm, SheetSelectionForm, UploadForm
from .models import ArquivoImportado, ExecucaoETL
from .services.audit import AuditContext
from .services.imports import confirm_import, prevalidate, preview_rows, receive_upload
from .services.processing import COMPLETE_STATUSES, comparison_row, process_import
from .services.readers import REQUIRED_COLUMNS, ImportValidationError

logger = logging.getLogger(__name__)


def _owned_file(request, pk):
    return get_object_or_404(ArquivoImportado, pk=pk, usuario=request.user)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def upload(request):
    form = UploadForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST":
        # O handler pode abortar antes de produzir request.FILES.
        if getattr(request, "upload_too_large", False):
            form.is_valid()
            form.add_error("arquivo", "O arquivo excede o limite de tamanho permitido.")
        elif form.is_valid():
            try:
                arquivo = receive_upload(
                    user=request.user,
                    uploaded_file=form.cleaned_data["arquivo"],
                    delimiter=form.cleaned_data["delimitador"],
                    sheet_name=form.cleaned_data["aba"] or None,
                    audit_context=AuditContext.for_user(request.user),
                )
            except ImportValidationError as exc:
                form.add_error("arquivo", str(exc))
            except (OSError, DatabaseError) as exc:
                logger.error("Falha ao receber arquivo (%s).", type(exc).__name__)
                form.add_error(
                    None,
                    "Não foi possível receber o arquivo. Verifique se o banco está disponível e tente novamente.",
                )
            else:
                return redirect("etl:detail", pk=arquivo.pk)
    try:
        arquivos = list(ArquivoImportado.objects.filter(usuario=request.user)[:10])
    except DatabaseError:
        arquivos = []
        if request.method == "GET":
            messages.error(
                request, "O banco de dados está indisponível. Tente novamente em instantes."
            )
    return render(
        request,
        "etl/upload.html",
        {
            "form": form,
            "max_upload_mib": settings.ETL_MAX_UPLOAD_BYTES / (1024 * 1024),
            "required_columns": REQUIRED_COLUMNS,
            "arquivos": arquivos,
        },
    )


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def detail(request, pk):
    arquivo = _owned_file(request, pk)
    sheet_form = None
    if len(arquivo.abas) > 1 and arquivo.status_validacao != ArquivoImportado.Status.IMPORTADO:
        sheet_form = SheetSelectionForm(
            request.POST if request.method == "POST" else None,
            sheet_names=arquivo.abas,
            initial={"aba": arquivo.aba_selecionada},
        )
    if request.method == "POST":
        if sheet_form and sheet_form.is_valid():
            try:
                prevalidate(
                    arquivo_id=arquivo.pk,
                    user=request.user,
                    sheet_name=sheet_form.cleaned_data["aba"],
                )
            except ImportValidationError as exc:
                messages.error(request, str(exc))
            return redirect("etl:detail", pk=arquivo.pk)
        if not sheet_form:
            messages.error(request, "Este arquivo não aguarda seleção de aba.")
            return redirect("etl:detail", pk=arquivo.pk)
    execucao = arquivo.execucoes.filter(tipo=ExecucaoETL.Tipo.IMPORTACAO).first()
    return render(
        request,
        "etl/detail.html",
        {
            "arquivo": arquivo,
            "execucao": execucao,
            "columns": arquivo.colunas,
            "preview_rows": preview_rows(arquivo, execucao),
            "preview_limit": settings.ETL_PREVIEW_LIMIT,
            "can_confirm": arquivo.status_validacao == ArquivoImportado.Status.VALIDO,
            "sheet_form": sheet_form,
            "latest_tratamento": arquivo.execucoes.filter(tipo=ExecucaoETL.Tipo.TRATAMENTO).first(),
        },
    )


@login_required
@never_cache
@require_POST
def confirm(request, pk):
    arquivo = _owned_file(request, pk)
    try:
        execucao = confirm_import(
            arquivo_id=arquivo.pk,
            user=request.user,
            audit_context=AuditContext.for_user(request.user),
        )
    except ImportValidationError as exc:
        messages.error(request, str(exc))
    except DatabaseError as exc:
        logger.error("Falha na confirmação de %s (%s).", arquivo.pk, type(exc).__name__)
        messages.error(request, "O banco de dados está indisponível. Tente confirmar novamente.")
    else:
        if execucao and execucao.status == ExecucaoETL.Status.CONCLUIDO:
            messages.success(request, "Registros brutos importados com sucesso.")
        else:
            messages.error(request, "A importação não foi concluída. Consulte o resumo abaixo.")
    return redirect("etl:detail", pk=arquivo.pk)


@login_required
@never_cache
@require_GET
def download(request, pk):
    arquivo = _owned_file(request, pk)
    try:
        source = arquivo.arquivo.open("rb")
    except OSError as exc:
        raise Http404("Arquivo original indisponível.") from exc
    response = FileResponse(
        source,
        as_attachment=True,
        filename=arquivo.nome_original,
        content_type="application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox"
    return response


@login_required
@never_cache
@require_POST
def process(request, pk):
    arquivo = _owned_file(request, pk)
    form = ProcessForm(request.POST)
    if not form.is_valid():
        messages.error(
            request, "Solicitação de tratamento inválida. Atualize a página e tente novamente."
        )
        return redirect("etl:processing", pk=arquivo.pk)
    try:
        execucao = process_import(
            arquivo_id=arquivo.pk,
            user=request.user,
            reprocess=form.cleaned_data["reprocessar"],
            expected_execution_id=form.cleaned_data["execucao_anterior"],
            audit_context=AuditContext.for_user(request.user),
        )
    except ImportValidationError as exc:
        messages.error(request, str(exc))
    except DatabaseError as exc:
        logger.error("Falha ao iniciar tratamento (%s).", type(exc).__name__)
        messages.error(
            request, "Não foi possível iniciar o tratamento. Tente novamente em instantes."
        )
    else:
        if execucao.status in COMPLETE_STATUSES:
            messages.success(
                request, "Tratamento concluído. Confira os resultados e alertas desta execução."
            )
        elif execucao.status == ExecucaoETL.Status.FALHOU:
            messages.error(request, execucao.erro_resumido)
        return redirect(
            reverse("etl:processing", kwargs={"pk": arquivo.pk})
            + "?"
            + urlencode({"execucao": execucao.pk})
        )
    return redirect("etl:processing", pk=arquivo.pk)


@login_required
@never_cache
@require_GET
def processing(request, pk):
    arquivo = _owned_file(request, pk)
    source = arquivo.execucoes.filter(
        tipo=ExecucaoETL.Tipo.IMPORTACAO, status=ExecucaoETL.Status.CONCLUIDO
    ).first()
    history = arquivo.execucoes.filter(tipo=ExecucaoETL.Tipo.TRATAMENTO).order_by(
        "-iniciado_em", "-pk"
    )
    latest = history.first()
    execucao = latest
    if "execucao" in request.GET:
        try:
            execucao = get_object_or_404(history, pk=request.GET["execucao"])
        except (ValueError, ValidationError) as exc:
            raise Http404("Execução não encontrada.") from exc
    clients = (
        execucao.clientes_tratados.select_related("registro_bruto")
        .prefetch_related("validacoes", "alteracoes")
        .order_by("registro_bruto__numero_linha")
        if execucao
        else []
    )
    page = Paginator(clients, 25).get_page(request.GET.get("page"))
    page.object_list = [comparison_row(cliente) for cliente in page.object_list]
    return render(
        request,
        "etl/processing.html",
        {
            "arquivo": arquivo,
            "source_execucao": source,
            "execucao": execucao,
            "execucoes": history,
            "metricas": execucao.metricas if execucao else {},
            "page_obj": page,
            "can_process": source is not None
            and arquivo.status_validacao == ArquivoImportado.Status.IMPORTADO
            and (latest is None or latest.status != ExecucaoETL.Status.EXECUTANDO),
            "process_form": ProcessForm(
                initial={
                    "reprocessar": latest is not None and latest.status in COMPLETE_STATUSES,
                    "execucao_anterior": latest.pk if latest else None,
                }
            ),
        },
    )
