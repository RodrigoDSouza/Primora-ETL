"""Arquivos Gold limitados e determinísticos, com recibo persistido na auditoria."""

import copy
import csv
import hashlib
import io
import json
import os
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import openpyxl
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from openpyxl.cell import WriteOnlyCell
from openpyxl.writer.excel import ExcelWriter

from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL

from . import gold
from .audit import operation_context, record_event
from .readers import REQUIRED_COLUMNS

EXPORT_VERSION = "5c.1"
COLUMNS = (
    "execucao_id",
    "numero_linha",
    *REQUIRED_COLUMNS,
    "bairro_agrupamento",
    "elegivel",
    "motivos_nao_elegibilidade",
)
CONTENT_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json; charset=utf-8",
}
MAX_ROWS = 50000
MAX_CELL_CHARS = 32767


@dataclass(frozen=True)
class ExportResult:
    conteudo: bytes
    nome_arquivo: str
    content_type: str
    sha256: str
    recibo: dict


class _LimitedBuffer(io.BytesIO):
    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def write(self, data):
        if self.tell() + len(data) > self.limit:
            raise ValidationError("O arquivo exportado excede o limite de tamanho.")
        return super().write(data)


def _check_text(value):
    if len(value) > MAX_CELL_CHARS or any(
        ord(char) < 32
        and char not in "\t\r\n"
        or 0xD800 <= ord(char) <= 0xDFFF
        or ord(char) in {0xFFFE, 0xFFFF}
        for char in value
    ):
        raise ValidationError(
            "Texto não representável com segurança nos formatos de exportação; nenhum valor foi truncado."
        )
    return value


def _rows(projection, only_eligible):
    result, source_bytes = [], 0
    records = projection["registros"]
    if (
        len(records) > min(settings.ETL_MAX_ROWS, MAX_ROWS)
        or len(records) * len(COLUMNS) > settings.ETL_MAX_CELLS
    ):
        raise ValidationError("A projeção excede os limites de linhas/células de exportação.")
    for record in records:  # A ordem numero_linha/PK é a ordem Gold; não ordenar por CNPJ/ID.
        if only_eligible and not record["elegivel"]:
            continue
        reasons = [
            {"campo": field, "codigo": code}
            for field, code in sorted(
                {(item["campo"], item["codigo"]) for item in record["motivos_nao_elegibilidade"]},
                key=lambda pair: (pair[0] or "", pair[1]),
            )
        ]
        row = {
            "execucao_id": record["execucao_id"],
            "numero_linha": record["numero_linha"],
            **{
                field: record["valores_efetivos"][field]
                for field in (*REQUIRED_COLUMNS, "bairro_agrupamento")
            },
            "elegivel": record["elegivel"],
            "motivos_nao_elegibilidade": reasons,
        }
        for value in row.values():
            text = (
                json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                if isinstance(value, list)
                else value
                if isinstance(value, str)
                else ""
            )
            _check_text(text)
            source_bytes += len(text.encode("utf-8"))
        if source_bytes > settings.ETL_MAX_EXPANDED_BYTES:
            raise ValidationError("Os dados selecionados excedem o orçamento de exportação.")
        result.append(row)
    return result


def _scalar(field, value):
    if field == "motivos_nao_elegibilidade":
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return value


def _csv_text(value):
    if value is None:
        return "\\N", False
    if isinstance(value, bool):
        return "true" if value else "false", False
    if not isinstance(value, str):
        return str(value), False
    index = 0
    while index < len(value) and (
        value[index].isspace() or unicodedata.category(value[index]) in {"Cc", "Cf"}
    ):
        index += 1
    probe = value[index : index + 1]
    if (
        value.startswith("'")
        or value.startswith(("\t", "\r", "\n"))
        or probe.startswith(("=", "+", "-", "@"))
    ):
        return "'" + value, True
    if value.startswith("\\"):
        return "\\" + value, False  # Distinguir texto literal do marcador de nulo.
    return value, False


def _csv(rows, output):
    output.write(b"\xef\xbb\xbf")
    protected = 0
    line = io.StringIO(newline="")
    writer = csv.writer(line, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    output.write(line.getvalue().encode("utf-8"))
    for row in rows:
        line.seek(0)
        line.truncate()
        values = []
        for field in COLUMNS:
            value = _scalar(field, row[field])
            if field == "data_cadastro" and value is not None:
                value = date.fromisoformat(value).strftime("%d/%m/%Y")
            encoded, escaped = _csv_text(value)
            protected += escaped
            values.append(encoded)
        writer.writerow(values)
        output.write(line.getvalue().encode("utf-8"))
    return protected


def _xlsx(rows, output):
    workbook = openpyxl.Workbook(write_only=True)
    workbook.properties.creator = "Primora ETL"
    workbook.properties.created = datetime(2000, 1, 1)
    workbook.properties.modified = datetime(2000, 1, 1)
    sheet = workbook.create_sheet("Dados Gold")
    raw = _LimitedBuffer(settings.ETL_MAX_EXPORT_BYTES)
    try:
        sheet.append(list(COLUMNS))
        for row in rows:
            cells = []
            for field in COLUMNS:
                value = _scalar(field, row[field])
                cell = WriteOnlyCell(sheet)
                if field == "data_cadastro" and value is not None:
                    cell.value = date.fromisoformat(value)
                    cell.number_format = "DD/MM/YYYY"
                elif isinstance(value, str):
                    cell.value = value
                    cell.data_type = "s"  # Inclui =, +, -, @ e strings como #N/A.
                    cell.number_format = "@"
                else:
                    cell.value = value
                cells.append(cell)
            sheet.append(cells)
        # Workbook.save() força modified=agora. O mesmo writer em um ZIP
        # gerenciado explicitamente preserva as propriedades fixas e fecha em erro.
        with ZipFile(raw, "w", ZIP_DEFLATED) as archive:
            ExcelWriter(workbook, archive).save()
        raw.seek(0)
        # Os cabeçalhos ZIP também recebem relógio do sistema; canonizá-los.
        with (
            ZipFile(raw) as source,
            ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=6) as target,
        ):
            if sum(item.file_size for item in source.infolist()) > settings.ETL_MAX_EXPANDED_BYTES:
                raise ValidationError("O XLSX excede o limite descompactado permitido.")
            for name in sorted(source.namelist()):
                data = source.read(name)
                info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type, info.create_system, info.external_attr = (
                    ZIP_DEFLATED,
                    3,
                    0o600 << 16,
                )
                target.writestr(info, data, compresslevel=6)
    finally:
        # openpyxl write_only utiliza XML temporário do próprio processo; limpar
        # também quando uma falha interrompe save(), antes do cleanup normal.
        try:
            if not sheet.closed:
                sheet.close()
        finally:
            writer = sheet._writer
            if writer is not None and os.path.isfile(writer.out):
                writer.cleanup()
            workbook.close()
            raw.close()
    return 0  # Strings explícitas dispensam alteração textual para proteção.


@transaction.atomic(durable=True)
def _audit_export(*, execution_id, user, context, metadata):
    execution = ExecucaoETL.objects.select_related("arquivo").get(
        pk=execution_id, arquivo__usuario=user
    )
    # Revalidar autorização no instante de registrar o recibo.
    document = ArquivoImportado.objects.select_for_update().get(
        pk=execution.arquivo_id, usuario=user
    )
    if not user.__class__.objects.filter(pk=user.pk, is_active=True).exists():
        raise PermissionDenied
    execution.arquivo = document
    parent = execution.eventos_auditoria.filter(
        operacao=EventoAuditoria.Operacao.TRATAMENTO_CONCLUIDO
    ).first()
    return record_event(
        operacao=EventoAuditoria.Operacao.EXPORTACAO_GERADA,
        context=context,
        resultado=EventoAuditoria.Resultado.SUCESSO,
        execucao=execution,
        evento_origem=parent,
        codigo_regra="EXPORTACAO_GOLD",
        versao_regra=EXPORT_VERSION,
        metadados=metadata,
    )


def export_gold(
    *, execucao_id, user, formato, referencia_gold, somente_elegiveis, projection_policy=None
):
    """Gera bytes + recibo após commit da auditoria. Sem arquivo/URL persistente.

    `referencia_gold` e seleção são obrigatórios; não infere o recorte mais recente.
    Chamar fora de transação externa para não entregar bytes sem auditoria durável.
    `projection_policy` é uma função opcional e confiável da fronteira de saída;
    não vem de entrada HTTP. Sua ausência preserva a projeção interna original.
    """
    context = operation_context(user)
    if not user.is_active:
        raise PermissionDenied
    if connection.in_atomic_block:
        raise ValidationError("Execute a exportação fora de uma transação externa.")
    if (
        not isinstance(formato, str)
        or formato not in CONTENT_TYPES
        or type(somente_elegiveis) is not bool
        or not isinstance(referencia_gold, dict)
    ):
        raise ValidationError("Informe formato, referência Gold e seleção explícita válidos.")
    source = ExecucaoETL.objects.get(pk=execucao_id, arquivo__usuario=user)
    if source.total_linhas > min(settings.ETL_MAX_ROWS, MAX_ROWS):
        raise ValidationError("A execução excede o limite de linhas de exportação.")
    projection = gold.project_gold(execucao_id=source.pk, user=user, referencia=referencia_gold)
    # Optional boundary policy: existing Python consumers keep the original contract.
    # Apply before generating bytes/audit so failures cannot leave a success receipt.
    if projection_policy is not None:
        projection = projection_policy(projection)
    rows = _rows(projection, somente_elegiveis)
    indicators = projection["indicadores"]
    counts = {
        "total_registros": indicators["total_registros"],
        "elegiveis": indicators["elegiveis"],
        "nao_elegiveis": indicators["nao_elegiveis"],
        "quantidade_exportada": len(rows),
        "quantidade_excluida": indicators["total_registros"] - len(rows),
    }
    descriptor = {
        "versao_exportacao": EXPORT_VERSION,
        "execucao_id": projection["execucao_id"],
        "referencia_gold": copy.deepcopy(projection["referencia"]),
        "versao_politica": projection["versao_politica"],
        "sha256_gold": projection["sha256_projecao"],
        "somente_elegiveis": somente_elegiveis,
        "contagens": counts,
    }
    with _LimitedBuffer(settings.ETL_MAX_EXPORT_BYTES) as output:
        if formato == "csv":
            protected = _csv(rows, output)
        elif formato == "xlsx":
            protected = _xlsx(rows, output)
        else:
            protected = 0
            for chunk in json.JSONEncoder(
                ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).iterencode({**descriptor, "registros": rows}):
                output.write(chunk.encode("utf-8"))
        content = output.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    metadata = {
        **counts,
        "referencia_gold": descriptor["referencia_gold"],
        "versao_politica": descriptor["versao_politica"],
        "versao_exportacao": EXPORT_VERSION,
        "formato": formato,
        "somente_elegiveis": somente_elegiveis,
        "sha256_gold": descriptor["sha256_gold"],
        "sha256_conteudo": digest,
        "tamanho_bytes": len(content),
        "celulas_protegidas": protected,
    }
    event = _audit_export(execution_id=source.pk, user=user, context=context, metadata=metadata)
    receipt = {
        **copy.deepcopy(metadata),
        "evento_id": str(event.pk),
        "usuario_id": user.pk,
        "gerado_em": event.criado_em.isoformat(),
    }
    mode = "elegiveis" if somente_elegiveis else "todos"
    filename = f"primora-gold-{source.pk}-{projection['sha256_projecao'][:12]}-{mode}.{formato}"
    return ExportResult(content, filename, CONTENT_TYPES[formato], digest, receipt)
