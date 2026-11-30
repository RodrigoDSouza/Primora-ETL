"""Exportações reais, PostgreSQL isolado e recibos duráveis sem arquivos públicos."""

import copy
import csv
import hashlib
import io
import json
from datetime import date, datetime
from unittest.mock import Mock
from zipfile import ZipFile

import openpyxl
import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, transaction
from openpyxl.worksheet._writer import ALL_TEMP_FILES

from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL
from apps.etl.services import exports
from apps.etl.services.audit import AuditContext, record_event
from apps.etl.services.exports import export_gold
from apps.etl.services.gold import project_gold
from apps.etl.services.review import decide_pending

from . import test_gold as fixtures

enabled_cep = fixtures.enabled_cep
postal_row = fixtures.postal_row
postal_import = fixtures.postal_import
no_real_postal_queries = fixtures.no_real_postal_queries
pending_factory = fixtures.pending_factory
gold_row = fixtures.gold_row
gold_factory = fixtures.gold_factory

# O serviço recusa transações externas: arquivo só pode sair após commit do recibo.
pytestmark = pytest.mark.django_db(transaction=True)
FORMATS = ("csv", "xlsx", "json")


def generate(execution, user, format="csv", only=True, reference=None):
    reference = (
        project_gold(execucao_id=execution.pk, user=user)["referencia"]
        if reference is None
        else reference
    )
    return export_gold(
        execucao_id=execution.pk,
        user=user,
        formato=format,
        referencia_gold=reference,
        somente_elegiveis=only,
    )


def records(result, format):
    if format == "json":
        return json.loads(result.conteudo)["registros"]
    if format == "csv":
        rows = list(
            csv.DictReader(
                io.StringIO(result.conteudo.decode("utf-8-sig"), newline=""), delimiter=";"
            )
        )
        for row in rows:
            for field, value in row.items():
                if value == "\\N":
                    row[field] = None
                elif value.startswith("'") or value.startswith("\\\\"):
                    row[field] = value[1:]
            if row["data_cadastro"] is not None:
                row["data_cadastro"] = (
                    datetime.strptime(row["data_cadastro"], "%d/%m/%Y").date().isoformat()
                )
            row["numero_linha"] = int(row["numero_linha"])
            row["elegivel"] = row["elegivel"] == "true"
            row["motivos_nao_elegibilidade"] = json.loads(row["motivos_nao_elegibilidade"])
        return rows
    workbook = openpyxl.load_workbook(io.BytesIO(result.conteudo), read_only=True, data_only=False)
    try:
        values = workbook.active.iter_rows(values_only=True)
        columns = next(values)
        rows = [dict(zip(columns, row, strict=True)) for row in values]
        for row in rows:
            if isinstance(row["data_cadastro"], (date, datetime)):
                row["data_cadastro"] = (
                    row["data_cadastro"].date().isoformat()
                    if isinstance(row["data_cadastro"], datetime)
                    else row["data_cadastro"].isoformat()
                )
            row["motivos_nao_elegibilidade"] = json.loads(row["motivos_nao_elegibilidade"])
        return rows
    finally:
        workbook.close()


@pytest.mark.parametrize("format", FORMATS)
def test_formats_export_effective_gold_and_persist_receipt(gold_factory, user, format, monkeypatch):
    execution = gold_factory()
    projection = project_gold(execucao_id=execution.pk, user=user)
    spy = Mock(wraps=exports.gold.project_gold)
    monkeypatch.setattr(exports.gold, "project_gold", spy)
    before = fixtures.history()
    result = generate(execution, user, format, reference=projection["referencia"])
    assert spy.call_args.kwargs == {
        "execucao_id": execution.pk,
        "user": user,
        "referencia": projection["referencia"],
    }
    row = records(result, format)[0]
    assert set(row) == set(exports.COLUMNS)
    assert row["execucao_id"] == str(execution.pk)
    assert row["id_cliente"] == "00017"
    assert row["cnpj"] == "12ABC34501DE35"
    assert row["cep"] == "01001000"
    assert row["data_cadastro"] == "2026-02-01"
    assert row["elegivel"] is True
    assert row["motivos_nao_elegibilidade"] == []
    assert hashlib.sha256(result.conteudo).hexdigest() == result.sha256
    assert result.nome_arquivo.endswith("-elegiveis." + format)
    receipt = result.recibo
    event = EventoAuditoria.objects.get(pk=receipt["evento_id"])
    assert event.operacao == "exportacao_gerada"
    assert event.usuario_iniciador == user and event.usuario_decisor_id is None
    assert event.origem == "usuario" and event.resultado == "sucesso"
    assert event.execucao_id == execution.pk
    assert event.evento_origem.operacao == "tratamento_concluido"
    assert event.metadados["referencia_gold"] == projection["referencia"]
    assert event.metadados["sha256_conteudo"] == result.sha256
    assert event.metadados["sha256_gold"] == projection["sha256_projecao"]
    assert event.metadados["quantidade_exportada"] == 1
    assert event.metadados["quantidade_excluida"] == 0
    assert receipt["gerado_em"] == event.criado_em.isoformat()
    after = fixtures.history()
    for name, rows in before.items():
        if name != "EventoAuditoria":
            assert after[name] == rows
    assert len(after["EventoAuditoria"]) == len(before["EventoAuditoria"]) + 1
    assert row["email"] not in json.dumps(event.metadados)
    assert execution.arquivo.arquivo.name not in json.dumps(event.metadados)




@pytest.mark.parametrize("format", FORMATS)
def test_all_export_formats_use_directly_corrected_gold_values(
    gold_factory, user, format
):
    execution = gold_factory()
    client = execution.clientes_tratados.get()
    fixtures.correct_and_validate(
        execution, client, user, {"email": "exportado@example.com"}
    )
    projection = project_gold(execucao_id=execution.pk, user=user)

    result = generate(
        execution, user, format, reference=projection["referencia"]
    )

    exported = records(result, format)
    assert len(exported) == 1
    assert exported[0]["email"] == "exportado@example.com"


@pytest.mark.parametrize("format", FORMATS)
def test_eligibility_selection_is_explicit_and_exclusions_are_counted(
    gold_factory, gold_row, user, format
):
    execution = gold_factory(
        rows=[gold_row, {**gold_row, "id_cliente": "2", "cnpj": "11111111111111"}]
    )
    only = generate(execution, user, format)
    all_rows = generate(execution, user, format, only=False)
    assert len(records(only, format)) == 1
    assert only.recibo["quantidade_excluida"] == 1
    rows = records(all_rows, format)
    assert len(rows) == 2
    assert rows[1]["elegivel"] is False
    assert {"campo": "cnpj", "codigo": "CNPJ_SEQUENCIA_REPETIDA"} in rows[1][
        "motivos_nao_elegibilidade"
    ]
    assert all_rows.recibo["quantidade_excluida"] == 0
    assert all_rows.recibo["nao_elegiveis"] == 1
    assert [row["numero_linha"] for row in rows] == [1, 2]


@pytest.mark.parametrize("format", FORMATS)
def test_zero_eligible_records_produces_explicit_empty_export(pending_factory, user, format):
    pending = pending_factory()
    result = generate(pending.execucao, user, format)
    assert records(result, format) == []
    assert result.recibo["quantidade_exportada"] == 0
    assert result.recibo["quantidade_excluida"] == result.recibo["total_registros"] == 1


@pytest.mark.parametrize("format", FORMATS)
def test_previous_reference_and_approved_decision(pending_factory, user, format):
    pending = pending_factory()
    reference = project_gold(execucao_id=pending.execucao_id, user=user)["referencia"]
    old = generate(pending.execucao, user, format, only=False, reference=reference)
    decide_pending(
        pendencia_id=pending.pk,
        user=user,
        resultado="aprovada",
        justificativa="Endereço conferido.",
    )
    replay = generate(pending.execucao, user, format, only=False, reference=reference)
    assert replay.conteudo == old.conteudo and replay.sha256 == old.sha256
    assert records(replay, format)[0]["bairro_informado"] == "Bairro informado"
    new = generate(pending.execucao, user, format)
    assert records(new, format)[0]["bairro_informado"] == "Sé"
    assert new.recibo["sha256_gold"] != old.recibo["sha256_gold"]


def test_formats_have_the_same_semantic_records_nulls_unicode_and_types(
    gold_factory, gold_row, user
):
    execution = gold_factory(
        rows=[
            {
                **gold_row,
                "razao_social": 'Empresa "São"; β',
                "email": None,
                "telefone": "11\n999",
                "data_cadastro": None,
                "vendedor_responsavel": None,
            }
        ]
    )
    by_format = {
        format: records(generate(execution, user, format, only=False), format) for format in FORMATS
    }
    assert by_format["csv"] == by_format["xlsx"] == by_format["json"]
    row = by_format["json"][0]
    assert row["email"] is row["data_cadastro"] is row["vendedor_responsavel"] is None
    assert row["telefone"] == "11\n999"
    assert row["razao_social"] == 'Empresa "São"; β'


@pytest.mark.parametrize(
    "value",
    ["=1+1", "+SUM(1,2)", "-1+1", "@SUM(1,2)", "\u200b=1+1", "'Texto", "\\N", "\\literal", "#N/A"],
)
def test_dangerous_spreadsheet_text_is_literal_and_reversible(gold_factory, gold_row, user, value):
    execution = gold_factory(rows=[{**gold_row, "razao_social": value}])
    csv_result = generate(execution, user, "csv")
    xlsx = generate(execution, user, "xlsx")
    assert records(csv_result, "csv")[0]["razao_social"] == value
    assert records(xlsx, "xlsx")[0]["razao_social"] == value
    assert records(generate(execution, user, "json"), "json")[0]["razao_social"] == value
    workbook = openpyxl.load_workbook(io.BytesIO(xlsx.conteudo), data_only=False)
    try:
        for row in workbook.active:
            assert all(cell.data_type != "f" for cell in row)
            assert all(cell.hyperlink is None for cell in row)
        cell = workbook.active.cell(2, exports.COLUMNS.index("razao_social") + 1)
        assert cell.data_type == "s"
    finally:
        workbook.close()


@pytest.mark.parametrize("prefix", ["", " ", "\t", "\r", "\n", "\ufeff", "\x1b", "\u200b"])
def test_csv_formula_escape_checks_invisible_prefixes(prefix):
    value = prefix + "=1+1"
    encoded, protected = exports._csv_text(value)
    assert protected and encoded == "'" + value


@pytest.mark.parametrize("format", FORMATS)
def test_identical_exports_have_identical_hash_and_separate_receipts(gold_factory, user, format):
    execution = gold_factory()
    first = generate(execution, user, format)
    second = generate(execution, user, format)
    assert first.conteudo == second.conteudo and first.sha256 == second.sha256
    assert first.recibo["evento_id"] != second.recibo["evento_id"]
    if format == "xlsx":
        with ZipFile(io.BytesIO(first.conteudo)) as archive:
            assert all(item.date_time == (1980, 1, 1, 0, 0, 0) for item in archive.infolist())
            assert b"2000-01-01T00:00:00Z" in archive.read("docProps/core.xml")
            assert not any(
                "externallinks" in name.lower() or "vba" in name.lower()
                for name in archive.namelist()
            )


@pytest.mark.parametrize("identity", ["none", "anonymous", "inactive", "other", "staff"])
def test_export_requires_active_owner(gold_factory, user, other_user, identity):
    execution = gold_factory()
    reference = project_gold(execucao_id=execution.pk, user=user)["referencia"]
    actor = other_user
    if identity == "none":
        actor = None
    elif identity == "anonymous":
        actor = AnonymousUser()
    elif identity == "inactive":
        user.is_active = False
        actor = user
    elif identity == "staff":
        other_user.is_staff = other_user.is_superuser = True
        other_user.save()
    with pytest.raises((PermissionDenied, ExecucaoETL.DoesNotExist)):
        export_gold(
            execucao_id=execution.pk,
            user=actor,
            formato="json",
            referencia_gold=reference,
            somente_elegiveis=False,
        )
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize(
    "option,value",
    [
        ("formato", "xls"),
        ("formato", []),
        ("somente_elegiveis", 1),
        ("somente_elegiveis", None),
        ("referencia_gold", None),
    ],
)
def test_parameters_are_strict(gold_factory, user, option, value):
    execution = gold_factory()
    params = {
        "execucao_id": execution.pk,
        "user": user,
        "formato": "csv",
        "somente_elegiveis": True,
        "referencia_gold": project_gold(execucao_id=execution.pk, user=user)["referencia"],
    }
    params[option] = value
    with pytest.raises(ValidationError):
        export_gold(**params)


def test_reference_from_another_execution_is_rejected(gold_factory, user):
    first, second = gold_factory(), gold_factory()
    reference = project_gold(execucao_id=first.pk, user=user)["referencia"]
    with pytest.raises(ValidationError):
        generate(second, user, reference=reference)
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize("format", FORMATS)
@pytest.mark.parametrize("bad_text", ["x\x01y", "x" * 32768])
def test_unrepresentable_cells_are_refused_without_truncation_or_audit(
    gold_factory, gold_row, user, format, bad_text
):
    execution = gold_factory(rows=[{**gold_row, "razao_social": bad_text}])
    with pytest.raises(ValidationError):
        generate(execution, user, format)
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize("format", FORMATS)
def test_output_size_limit_leaves_no_audit_or_temp_files(gold_factory, user, settings, format):
    execution = gold_factory()
    settings.ETL_MAX_EXPORT_BYTES = 128
    before = list(ALL_TEMP_FILES)
    with pytest.raises(ValidationError):
        generate(execution, user, format)
    assert ALL_TEMP_FILES == before
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize("limit", ["rows", "cells", "source_bytes", "expanded_xlsx"])
def test_input_and_expansion_budgets_are_enforced(gold_factory, gold_row, user, settings, limit):
    execution = gold_factory(rows=[gold_row, {**gold_row, "id_cliente": "2"}])
    format = "csv"
    if limit == "rows":
        settings.ETL_MAX_ROWS = 1
    elif limit == "cells":
        settings.ETL_MAX_CELLS = 1
    elif limit == "source_bytes":
        settings.ETL_MAX_EXPANDED_BYTES = 10
    else:
        settings.ETL_MAX_EXPANDED_BYTES = 4000  # Texto cabe, pacote XLSX descompactado não.
        format = "xlsx"
    with pytest.raises(ValidationError):
        generate(execution, user, format)
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize(
    "failure", ["writer", "audit", "audit_after_insert", "authorization_changed"]
)
def test_failures_do_not_return_partial_export_or_false_audit(
    gold_factory, user, monkeypatch, failure
):
    execution = gold_factory()

    def fail(*args, **kwargs):
        raise DatabaseError("synthetic")

    if failure == "writer":
        monkeypatch.setattr(exports, "_csv", fail)
    elif failure == "audit":
        monkeypatch.setattr(exports, "record_event", fail)
    elif failure == "audit_after_insert":
        original = exports.record_event

        def insert_then_fail(**kwargs):
            original(**kwargs)
            fail()

        monkeypatch.setattr(exports, "record_event", insert_then_fail)
    else:
        original = exports._csv

        def generate_then_deactivate(*args):
            count = original(*args)
            user.__class__.objects.filter(pk=user.pk).update(is_active=False)
            return count

        monkeypatch.setattr(exports, "_csv", generate_then_deactivate)
    with pytest.raises((DatabaseError, PermissionDenied)):
        generate(execution, user)
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


def test_xlsx_writer_failure_cleans_owned_temporary_xml(gold_factory, user, monkeypatch):
    execution = gold_factory()
    before = list(ALL_TEMP_FILES)
    monkeypatch.setattr(exports.ExcelWriter, "save", Mock(side_effect=OSError("synthetic")))
    with pytest.raises(OSError):
        generate(execution, user, "xlsx")
    assert ALL_TEMP_FILES == before
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


def test_outer_transaction_is_refused_before_generating_bytes(gold_factory, user):
    execution = gold_factory()
    reference = project_gold(execucao_id=execution.pk, user=user)["referencia"]
    with transaction.atomic(), pytest.raises(ValidationError, match="transação externa"):
        generate(execution, user, reference=reference)
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


def test_export_does_not_persist_artifacts_or_expose_private_original(gold_factory, user, settings):
    execution = gold_factory()
    before = sorted(
        path.relative_to(settings.PRIVATE_UPLOAD_ROOT).as_posix()
        for path in settings.PRIVATE_UPLOAD_ROOT.rglob("*")
        if path.is_file()
    )
    for format in FORMATS:
        result = generate(execution, user, format)
        assert "/" not in result.nome_arquivo and "\\" not in result.nome_arquivo
        assert not hasattr(result, "url")
    after = sorted(
        path.relative_to(settings.PRIVATE_UPLOAD_ROOT).as_posix()
        for path in settings.PRIVATE_UPLOAD_ROOT.rglob("*")
        if path.is_file()
    )
    assert after == before


@pytest.mark.parametrize(
    "change", ["payload", "format", "hash", "count", "reference", "dependencies"]
)
def test_export_audit_contract_rejects_unapproved_metadata(gold_factory, user, change):
    execution = gold_factory()
    result = generate(execution, user, "json")
    metadata = copy.deepcopy(EventoAuditoria.objects.get(pk=result.recibo["evento_id"]).metadados)
    metadata.pop("canal")
    if change == "payload":
        metadata["payload"] = {"email": "nao-publicar@example.com"}
    elif change == "format":
        metadata["formato"] = []
    elif change == "hash":
        metadata["sha256_conteudo"] = "inválido"
    elif change == "count":
        metadata["quantidade_exportada"] = -1
    elif change == "reference":
        metadata["referencia_gold"]["execucao_id"] = str(ArquivoImportado.objects.get().pk)
    else:
        metadata["referencia_gold"]["dependencias"]["email"] = "conteudo@example.com"
    count = EventoAuditoria.objects.count()
    with pytest.raises(ValidationError):
        record_event(
            operacao="exportacao_gerada",
            context=AuditContext.for_user(user),
            resultado="sucesso",
            execucao=execution,
            metadados=metadata,
        )
    assert EventoAuditoria.objects.count() == count


def test_export_metadata_is_not_allowed_on_other_operations(gold_factory, user):
    execution = gold_factory()
    result = generate(execution, user)
    metadata = copy.deepcopy(EventoAuditoria.objects.get(pk=result.recibo["evento_id"]).metadados)
    metadata.pop("canal")
    with pytest.raises(ValidationError):
        record_event(
            operacao="tratamento_concluido",
            context=AuditContext.for_user(user),
            resultado="sucesso",
            execucao=execution,
            metadados=metadata,
        )
