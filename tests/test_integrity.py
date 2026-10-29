"""Integrity guarantees spanning private storage, transactions, and administration."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, IntegrityError, transaction
from django.urls import reverse

from apps.etl.models import ArquivoImportado, ExecucaoETL, RegistroBruto
from apps.etl.services.imports import prevalidate
from apps.etl.services.readers import ImportValidationError

from .conftest import COLUMNS

pytestmark = pytest.mark.django_db


def upload(client, document):
    response = client.post(reverse("etl:upload"), {"arquivo": document, "delimitador": ";"})
    assert response.status_code == 302
    return ArquivoImportado.objects.get(pk=response.url.rstrip("/").split("/")[-1])


def confirm(client, arquivo):
    return client.post(reverse("etl:confirm", args=[arquivo.pk]), follow=True)


@pytest.fixture
def multisheet_file(sample_row):
    from openpyxl import Workbook

    workbook = Workbook()
    for index, name in enumerate(("Primeira", "Segunda")):
        worksheet = workbook.active if index == 0 else workbook.create_sheet()
        worksheet.title = name
        worksheet.append(list(COLUMNS))
        row = {**sample_row, "id_cliente": "00001" if index == 0 else "00002"}
        worksheet.append([row[column] for column in COLUMNS])
    stream = io.BytesIO()
    workbook.save(stream)
    workbook.close()
    return SimpleUploadedFile("duas-abas.xlsx", stream.getvalue())


def test_original_tampering_is_detected_even_when_size_is_unchanged(
    authenticated_client, upload_file
):
    arquivo = upload(authenticated_client, upload_file())
    assert arquivo.status_validacao == "valido"
    with arquivo.arquivo.open("rb") as source:
        original = source.read()
    changed = original.replace(b"00017", b"99999", 1)
    assert changed != original
    assert len(changed) == len(original)
    with arquivo.arquivo.storage.open(arquivo.arquivo.name, "wb") as target:
        target.write(changed)

    response = confirm(authenticated_client, arquivo)
    assert response.status_code == 200
    arquivo.refresh_from_db()
    assert arquivo.status_validacao == "invalido"
    assert "integridade" in arquivo.mensagem_validacao.lower()
    assert not ExecucaoETL.objects.exists()
    assert not RegistroBruto.objects.exists()


def test_imported_sheet_cannot_be_changed_through_http_or_service(
    authenticated_client, user, multisheet_file
):
    arquivo = upload(authenticated_client, multisheet_file)
    response = authenticated_client.post(
        reverse("etl:detail", args=[arquivo.pk]), {"aba": "Primeira"}
    )
    assert response.status_code == 302
    assert confirm(authenticated_client, arquivo).status_code == 200
    arquivo.refresh_from_db()
    assert arquivo.aba_selecionada == "Primeira"
    original_record = RegistroBruto.objects.get().dados_originais

    response = authenticated_client.post(
        reverse("etl:detail", args=[arquivo.pk]), {"aba": "Segunda"}
    )
    assert response.status_code == 302
    with pytest.raises(ImportValidationError, match="concluída"):
        prevalidate(arquivo_id=arquivo.pk, user=user, sheet_name="Segunda")

    arquivo.refresh_from_db()
    assert arquivo.status_validacao == "importado"
    assert arquivo.aba_selecionada == "Primeira"
    assert RegistroBruto.objects.get().dados_originais == original_record
    assert original_record["id_cliente"] == "00001"
    assert ExecucaoETL.objects.count() == 1


def test_partial_failure_rolls_back_and_retry_succeeds_once(
    authenticated_client, upload_file, sample_row, monkeypatch
):
    rows = [sample_row, {**sample_row, "id_cliente": "00018"}]
    arquivo = upload(authenticated_client, upload_file(rows=rows))
    real_bulk_create = RegistroBruto.objects.bulk_create

    def insert_part_then_fail(objects, **kwargs):
        real_bulk_create(objects[:1], **kwargs)
        raise DatabaseError("simulated interruption after first inserted record")

    with monkeypatch.context() as patch:
        patch.setattr(RegistroBruto.objects, "bulk_create", insert_part_then_fail)
        assert confirm(authenticated_client, arquivo).status_code == 200

    arquivo.refresh_from_db()
    assert arquivo.status_validacao == "valido"
    failed_execution = ExecucaoETL.objects.get(arquivo=arquivo)
    assert failed_execution.status == "falhou"
    assert failed_execution.finalizado_em is not None
    assert failed_execution.erro_resumido
    assert not failed_execution.registros.exists()
    assert not RegistroBruto.objects.exists()

    assert confirm(authenticated_client, arquivo).status_code == 200
    assert confirm(authenticated_client, arquivo).status_code == 200
    arquivo.refresh_from_db()
    assert arquivo.status_validacao == "importado"
    assert ExecucaoETL.objects.filter(arquivo=arquivo, status="falhou").count() == 1
    completed = ExecucaoETL.objects.get(arquivo=arquivo, status="concluido")
    assert completed.total_linhas == 2
    assert list(completed.registros.values_list("dados_originais", flat=True)) == rows
    assert RegistroBruto.objects.count() == 2


@pytest.mark.parametrize("model_name", ["arquivoimportado", "execucaoetl", "registrobruto"])
def test_admin_allows_inspection_but_rejects_mutations(
    authenticated_client, upload_file, django_user_model, model_name
):
    arquivo = upload(authenticated_client, upload_file())
    confirm(authenticated_client, arquivo)
    objects = {
        "arquivoimportado": arquivo,
        "execucaoetl": ExecucaoETL.objects.get(),
        "registrobruto": RegistroBruto.objects.get(),
    }
    instance = objects[model_name]
    admin_user = django_user_model.objects.create_superuser(
        username="administrador-sintetico", password=None
    )
    authenticated_client.force_login(admin_user)
    detail_url = reverse(f"admin:etl_{model_name}_change", args=[instance.pk])

    response = authenticated_client.get(detail_url)
    assert response.status_code == 200
    assert b'name="_save"' not in response.content
    assert arquivo.arquivo.name.encode() not in response.content
    assert (
        authenticated_client.post(detail_url, {"status_validacao": "invalido"}).status_code == 403
    )
    assert authenticated_client.get(reverse(f"admin:etl_{model_name}_add")).status_code == 403
    assert (
        authenticated_client.post(
            reverse(f"admin:etl_{model_name}_delete", args=[instance.pk]), {"post": "yes"}
        ).status_code
        == 403
    )
    assert type(instance).objects.filter(pk=instance.pk).exists()
    arquivo.refresh_from_db()
    assert arquivo.status_validacao == "importado"


def test_upload_history_contains_only_current_users_files(
    authenticated_client, user, other_user, upload_file
):
    own = upload(authenticated_client, upload_file(filename="arquivo-proprio.csv"))
    authenticated_client.force_login(other_user)
    foreign = upload(authenticated_client, upload_file(filename="arquivo-outro-usuario.csv"))
    authenticated_client.force_login(user)
    response = authenticated_client.get(reverse("etl:upload"))
    assert response.status_code == 200
    assert list(response.context["arquivos"]) == [own]
    assert own.nome_original in response.content.decode()
    assert foreign.nome_original not in response.content.decode()


@pytest.mark.parametrize("invalid_sheet", ["", "Aba inexistente", "../segredo"])
def test_invalid_sheet_choice_is_a_form_error_without_state_changes(
    authenticated_client, multisheet_file, invalid_sheet
):
    arquivo = upload(authenticated_client, multisheet_file)
    response = authenticated_client.post(
        reverse("etl:detail", args=[arquivo.pk]), {"aba": invalid_sheet}
    )
    assert response.status_code == 200
    assert "aba" in response.context["sheet_form"].errors
    assert "Traceback" not in response.content.decode()
    arquivo.refresh_from_db()
    assert arquivo.status_validacao == "pendente"
    assert arquivo.aba_selecionada == ""
    assert not ExecucaoETL.objects.exists()
    assert not RegistroBruto.objects.exists()


def test_database_enforces_unique_source_line_per_execution(authenticated_client, upload_file):
    arquivo = upload(authenticated_client, upload_file())
    confirm(authenticated_client, arquivo)
    original = RegistroBruto.objects.get()
    with pytest.raises(IntegrityError), transaction.atomic():
        RegistroBruto.objects.create(
            execucao=original.execucao,
            numero_linha=original.numero_linha,
            dados_originais={"attempted": "duplicate"},
        )
    assert RegistroBruto.objects.count() == 1
    assert RegistroBruto.objects.get().dados_originais == original.dados_originais
