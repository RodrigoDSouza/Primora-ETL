"""Recepção, pré-validação e persistência bruta; nenhuma transformação cadastral."""

import hashlib
import hmac
import json
import logging
from pathlib import Path

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL, RegistroBruto

from .audit import AuditContext, operation_context, record_event
from .import_access import ImportAccessContext
from .readers import ImportValidationError, SheetSelectionRequired, inspect_file
from .temporary_import_access import issue_temporary_access

logger = logging.getLogger(__name__)


def _digest(file_obj):
    file_obj.seek(0)
    digest = hashlib.sha256()
    size = 0
    for chunk in iter(lambda: file_obj.read(64 * 1024), b""):
        size += len(chunk)
        if size > settings.ETL_MAX_UPLOAD_BYTES:
            raise ImportValidationError("O arquivo excede o limite de tamanho permitido.")
        digest.update(chunk)
    file_obj.seek(0)
    return digest.hexdigest(), size


def receive_upload(
    *,
    user=None,
    uploaded_file,
    delimiter=";",
    sheet_name=None,
    audit_context=None,
    return_temporary_secret=False,
):
    if user is None:
        if not return_temporary_secret:
            raise PermissionDenied
        context = audit_context if audit_context is not None else AuditContext.temporary()
        if not isinstance(context, AuditContext) or context.canal != "temporario":
            raise PermissionDenied
    else:
        if return_temporary_secret:
            raise PermissionDenied
        context = operation_context(user, audit_context)
    digest, size = _digest(uploaded_file)
    # Nome original serve apenas para exibição e Content-Disposition, nunca como caminho.
    original_name = uploaded_file.name.replace("\\", "/").rsplit("/", 1)[-1]
    original_name = "".join(char for char in original_name if ord(char) >= 32)[:255]
    extension = Path(original_name).suffix.lower()
    if extension not in {".csv", ".xls", ".xlsx", ".json"}:
        raise ImportValidationError("Formato não permitido. Envie CSV, XLS, XLSX ou JSON.")
    if not size:
        raise ImportValidationError("O arquivo está vazio.")
    arquivo = ArquivoImportado(
        usuario=user,
        nome_original=original_name,
        formato=extension[1:],
        tamanho_bytes=size,
        sha256=digest,
        delimitador=delimiter,
    )
    try:
        arquivo.arquivo.save(original_name, uploaded_file, save=False)
        with transaction.atomic():
            arquivo.save()
            record_event(
                operacao=EventoAuditoria.Operacao.ARQUIVO_RECEBIDO,
                context=context,
                resultado=EventoAuditoria.Resultado.SUCESSO,
                arquivo=arquivo,
            )
            secret = issue_temporary_access(arquivo) if user is None else None
    except Exception:
        # File storage não participa de transações do ORM: não deixar órfão se INSERT falhar.
        if arquivo.arquivo.name:
            arquivo.arquivo.delete(save=False)
        raise
    if user is None:
        access_context = ImportAccessContext.for_temporary_secret(
            arquivo_id=arquivo.pk,
            secret=secret,
        )
        prevalidate(
            arquivo_id=arquivo.pk,
            access_context=access_context,
            sheet_name=sheet_name,
        )
    else:
        prevalidate(arquivo_id=arquivo.pk, user=user, sheet_name=sheet_name)
    arquivo.refresh_from_db()
    if user is None:
        return arquivo, secret
    return arquivo


def _read_original(arquivo, sheet_name):
    with arquivo.arquivo.open("rb") as source:
        digest, size = _digest(source)
        if size != arquivo.tamanho_bytes or not hmac.compare_digest(digest, arquivo.sha256):
            raise ImportValidationError(
                "A integridade do arquivo original não pôde ser confirmada. Envie o arquivo novamente."
            )
        return inspect_file(
            source,
            filename=arquivo.nome_original,
            delimiter=arquivo.delimitador,
            sheet_name=sheet_name or None,
        )


def _locked_file(arquivo_id, *, user=None, access_context=None):
    arquivo = ArquivoImportado.objects.select_for_update().get(pk=arquivo_id)
    if access_context is not None:
        if user is not None or not isinstance(access_context, ImportAccessContext):
            raise PermissionDenied
        access_context.assert_file(arquivo)
        return arquivo
    context = ImportAccessContext.for_authenticated_user(arquivo=arquivo, user=user)
    context.assert_file(arquivo)
    return arquivo


@transaction.atomic
def prevalidate(*, arquivo_id, user=None, access_context=None, sheet_name=None):
    arquivo = _locked_file(
        arquivo_id,
        user=user,
        access_context=access_context,
    )
    if arquivo.status_validacao == ArquivoImportado.Status.IMPORTADO:
        raise ImportValidationError("A importação já foi concluída; a aba não pode ser alterada.")
    try:
        result = _read_original(arquivo, sheet_name)
    except SheetSelectionRequired as exc:
        arquivo.abas = exc.sheet_names
        arquivo.aba_selecionada = ""
        arquivo.status_validacao = ArquivoImportado.Status.PENDENTE
        arquivo.mensagem_validacao = str(exc)
        arquivo.colunas = []
        arquivo.total_linhas = 0
    except (ImportValidationError, OSError) as exc:
        arquivo.status_validacao = ArquivoImportado.Status.INVALIDO
        arquivo.mensagem_validacao = (
            str(exc)
            if isinstance(exc, ImportValidationError)
            else "Não foi possível acessar o original. Envie o arquivo novamente."
        )
        arquivo.colunas = []
        arquivo.total_linhas = 0
    else:
        arquivo.status_validacao = ArquivoImportado.Status.VALIDO
        arquivo.colunas = result.columns
        arquivo.total_linhas = result.total_linhas
        arquivo.abas = result.sheet_names
        arquivo.aba_selecionada = result.selected_sheet or ""
        arquivo.mensagem_validacao = "As 11 colunas obrigatórias foram identificadas. Confira o resumo e confirme a importação dos dados brutos."
    arquivo.save()
    return arquivo


@transaction.atomic
def confirm_import(*, arquivo_id, user, audit_context=None):
    context = operation_context(user, audit_context)
    arquivo = _locked_file(arquivo_id, user=user)
    if arquivo.status_validacao == ArquivoImportado.Status.IMPORTADO:
        return arquivo.execucoes.get(
            tipo=ExecucaoETL.Tipo.IMPORTACAO, status=ExecucaoETL.Status.CONCLUIDO
        )
    if arquivo.status_validacao != ArquivoImportado.Status.VALIDO:
        raise ImportValidationError(
            "Conclua a pré-validação do arquivo antes de confirmar a importação."
        )
    received_event = arquivo.eventos_auditoria.filter(
        operacao=EventoAuditoria.Operacao.ARQUIVO_RECEBIDO,
        resultado=EventoAuditoria.Resultado.SUCESSO,
    ).first()
    try:
        result = _read_original(arquivo, arquivo.aba_selecionada)
    except (ImportValidationError, OSError) as exc:
        arquivo.status_validacao = ArquivoImportado.Status.INVALIDO
        arquivo.mensagem_validacao = (
            str(exc)
            if isinstance(exc, ImportValidationError)
            else "Não foi possível acessar o original. Envie o arquivo novamente."
        )
        arquivo.save(update_fields=["status_validacao", "mensagem_validacao"])
        record_event(
            operacao=EventoAuditoria.Operacao.IMPORTACAO_CONFIRMADA,
            context=context,
            resultado=EventoAuditoria.Resultado.FALHA,
            arquivo=arquivo,
            evento_origem=received_event,
            metadados={"motivo": "original_indisponivel"},
        )
        return None
    execucao = ExecucaoETL.objects.create(arquivo=arquivo, usuario=user)
    try:
        # Savepoint permite registrar falha sem conservar um lote parcialmente inserido.
        with transaction.atomic():
            RegistroBruto.objects.bulk_create(
                [
                    RegistroBruto(execucao=execucao, numero_linha=index, dados_originais=row)
                    for index, row in enumerate(result.rows, start=1)
                ],
                batch_size=500,
            )
    except Exception as exc:
        logger.error("Falha na persistência da execução %s (%s).", execucao.pk, type(exc).__name__)
        execucao.status = ExecucaoETL.Status.FALHOU
        execucao.erro_resumido = "Não foi possível concluir a importação. Nenhum registro deste lote foi salvo. Tente novamente."
    else:
        execucao.status = ExecucaoETL.Status.CONCLUIDO
        execucao.total_linhas = result.total_linhas
        arquivo.status_validacao = ArquivoImportado.Status.IMPORTADO
        arquivo.mensagem_validacao = "Importação concluída. O original e os registros brutos foram preservados, sem limpeza ou enriquecimento."
        arquivo.save(update_fields=["status_validacao", "mensagem_validacao"])
    execucao.finalizado_em = timezone.now()
    execucao.save(update_fields=["status", "total_linhas", "erro_resumido", "finalizado_em"])
    if execucao.status == ExecucaoETL.Status.FALHOU:
        record_event(
            operacao=EventoAuditoria.Operacao.EXECUCAO_FALHOU,
            context=context,
            origem=EventoAuditoria.Origem.SISTEMA,
            resultado=EventoAuditoria.Resultado.FALHA,
            arquivo=arquivo,
            execucao=execucao,
            evento_origem=received_event,
            metadados={"motivo": "falha_persistencia"},
        )
    else:
        record_event(
            operacao=EventoAuditoria.Operacao.IMPORTACAO_CONFIRMADA,
            context=context,
            resultado=EventoAuditoria.Resultado.SUCESSO,
            arquivo=arquivo,
            execucao=execucao,
            evento_origem=received_event,
            metadados={"total_linhas": execucao.total_linhas},
        )
    return execucao


@transaction.atomic
def preview_original_rows(*, arquivo_id, access_context):
    """Retorna uma amostra do original após validar a credencial temporária."""
    arquivo = _locked_file(arquivo_id, access_context=access_context)
    if arquivo.status_validacao != ArquivoImportado.Status.VALIDO:
        raise ImportValidationError(
            "Conclua a pré-validação antes de consultar a prévia do arquivo."
        )

    result = _read_original(arquivo, arquivo.aba_selecionada)

    def display(value):
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return value

    return [
        {column: display(row.get(column)) for column in arquivo.colunas}
        for row in result.rows[: settings.ETL_PREVIEW_LIMIT]
    ]


def preview_rows(arquivo, execucao):
    if not execucao or execucao.status != ExecucaoETL.Status.CONCLUIDO:
        return []
    rows = execucao.registros.order_by("numero_linha").values_list("dados_originais", flat=True)[
        : settings.ETL_PREVIEW_LIMIT
    ]

    def display(value):
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return value

    return [[display(row.get(column)) for column in arquivo.colunas] for row in rows]


@transaction.atomic
def build_prevalidation_report(*, arquivo_id, access_context):
    """Classifica campos obrigatórios vazios sem modificar os registros originais.

    A contagem considera todas as linhas; os detalhes retornados são limitados
    ao mesmo limite de prévia utilizado pela API.
    """
    from apps.etl.services.readers import REQUIRED_COLUMNS

    arquivo = _locked_file(arquivo_id, access_context=access_context)
    if arquivo.status_validacao != ArquivoImportado.Status.VALIDO:
        raise ImportValidationError(
            "Conclua a pré-validação estrutural antes de consultar os alertas."
        )

    result = _read_original(arquivo, arquivo.aba_selecionada)
    total_com_alertas = 0
    total_alertas = 0
    alertas_por_linha = []

    for numero_linha, row in enumerate(result.rows, start=1):
        alertas = []
        for coluna in REQUIRED_COLUMNS:
            valor = row.get(coluna)
            vazio = valor is None or (isinstance(valor, str) and not valor.strip())
            if vazio:
                alertas.append(
                    {
                        "codigo": "campo_obrigatorio_vazio",
                        "tipo": "alerta",
                        "campo": coluna,
                        "mensagem": f"O campo obrigatório {coluna} está vazio.",
                    }
                )
        if alertas:
            total_com_alertas += 1
            total_alertas += len(alertas)
            if numero_linha <= settings.ETL_PREVIEW_LIMIT:
                alertas_por_linha.append(
                    {
                        "numero_linha": numero_linha,
                        "status": "com_alerta",
                        "alertas": alertas,
                    }
                )

    return {
        "total_registros": result.total_linhas,
        "registros_com_alertas": total_com_alertas,
        "registros_sem_alertas": result.total_linhas - total_com_alertas,
        "total_alertas": total_alertas,
        "limite_detalhes": settings.ETL_PREVIEW_LIMIT,
        "detalhes_limitados": total_com_alertas > len(alertas_por_linha),
        "alertas_por_linha": alertas_por_linha,
    }
