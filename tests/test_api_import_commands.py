import io
import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from openpyxl import Workbook

pytestmark = pytest.mark.django_db


def test_api_upload_confirm_and_preview(authenticated_client, upload_file, sample_row):
    upload_response = authenticated_client.post(
        reverse("api:importacao-upload"),
        {
            "arquivo": upload_file(),
            "delimitador": ";",
        },
    )

    assert upload_response.status_code == 201
    uploaded = upload_response.json()
    arquivo_id = uploaded["id"]

    assert uploaded["status_validacao"] == "valido"
    assert uploaded["total_linhas"] == 1

    preview_url = reverse("api:importacao-previa", kwargs={"pk": arquivo_id})
    before_confirmation = authenticated_client.get(preview_url)

    assert before_confirmation.status_code == 200
    assert before_confirmation.json()["registros"] == []

    confirm_response = authenticated_client.post(
        reverse("api:importacao-confirmar", kwargs={"pk": arquivo_id})
    )

    assert confirm_response.status_code == 200
    execution = confirm_response.json()
    assert execution["status"] == "concluido"
    assert execution["total_linhas"] == 1

    preview_response = authenticated_client.get(preview_url)

    assert preview_response.status_code == 200
    assert preview_response.json()["registros"] == [sample_row]


def test_api_prevalidate_selects_spreadsheet_sheet(authenticated_client, sample_row):
    workbook = Workbook()

    first_sheet = workbook.active
    first_sheet.title = "Primeira"
    first_sheet.append(list(sample_row))
    first_sheet.append(list(sample_row.values()))

    selected_sheet = workbook.create_sheet("Escolhida")
    selected_sheet.append(list(sample_row))
    selected_row = {**sample_row, "id_cliente": "00002"}
    selected_sheet.append(list(selected_row.values()))

    stream = io.BytesIO()
    workbook.save(stream)
    workbook.close()

    document = SimpleUploadedFile(
        "duas-abas.xlsx",
        stream.getvalue(),
        content_type="application/octet-stream",
    )

    upload_response = authenticated_client.post(
        reverse("api:importacao-upload"),
        {"arquivo": document, "delimitador": ";"},
    )

    assert upload_response.status_code == 201
    uploaded = upload_response.json()
    arquivo_id = uploaded["id"]

    assert uploaded["status_validacao"] == "pendente"
    assert set(uploaded["abas"]) == {"Primeira", "Escolhida"}

    prevalidate_response = authenticated_client.post(
        reverse("api:importacao-prevalidar", kwargs={"pk": arquivo_id}),
        data=json.dumps({"aba": "Escolhida"}),
        content_type="application/json",
    )

    assert prevalidate_response.status_code == 200
    assert prevalidate_response.json()["status_validacao"] == "valido"
    assert prevalidate_response.json()["aba_selecionada"] == "Escolhida"

    confirm_response = authenticated_client.post(
        reverse("api:importacao-confirmar", kwargs={"pk": arquivo_id})
    )

    assert confirm_response.status_code == 200

    preview_response = authenticated_client.get(
        reverse("api:importacao-previa", kwargs={"pk": arquivo_id})
    )

    assert preview_response.status_code == 200
    assert preview_response.json()["registros"][0]["id_cliente"] == "00002"


def test_api_commands_do_not_allow_access_to_another_users_file(
    authenticated_client, other_user, upload_file
):
    upload_response = authenticated_client.post(
        reverse("api:importacao-upload"),
        {"arquivo": upload_file(), "delimitador": ";"},
    )

    assert upload_response.status_code == 201
    arquivo_id = upload_response.json()["id"]

    authenticated_client.force_login(other_user)

    preview_response = authenticated_client.get(
        reverse("api:importacao-previa", kwargs={"pk": arquivo_id})
    )
    confirm_response = authenticated_client.post(
        reverse("api:importacao-confirmar", kwargs={"pk": arquivo_id})
    )

    assert preview_response.status_code == 404
    assert confirm_response.status_code == 404


def test_anonymous_temporary_upload_returns_one_time_secret_and_audits_origin(client, upload_file):
    from apps.etl.models import AcessoTemporarioImportacao, ArquivoImportado, EventoAuditoria

    response = client.post(
        reverse("api:importacao-upload-temporario"),
        {"arquivo": upload_file(), "delimitador": ";"},
    )

    assert response.status_code == 201
    payload = response.json()
    secret = payload["access_token"]
    arquivo = ArquivoImportado.objects.get(pk=payload["id"])
    access = AcessoTemporarioImportacao.objects.get(arquivo=arquivo)
    event = EventoAuditoria.objects.get(arquivo=arquivo)

    assert arquivo.usuario_id is None
    assert arquivo.status_validacao == "valido"
    assert secret
    assert access.segredo_hash != secret
    assert event.origem == EventoAuditoria.Origem.SISTEMA
    assert event.usuario_iniciador_id is None
    assert event.metadados["canal"] == "temporario"
    assert "no-store" in response["Cache-Control"]
    assert "private" in response["Cache-Control"]
    assert response["Pragma"] == "no-cache"


def test_anonymous_temporary_prevalidation_requires_matching_secret(client, upload_file):
    from apps.etl.models import ArquivoImportado

    upload = client.post(
        reverse("api:importacao-upload-temporario"),
        {"arquivo": upload_file(), "delimitador": ";"},
    )
    assert upload.status_code == 201
    payload = upload.json()
    arquivo = ArquivoImportado.objects.get(pk=payload["id"])
    url = reverse(
        "api:importacao-prevalidar-temporaria",
        kwargs={"pk": payload["id"]},
    )
    body = json.dumps({"aba": "Clientes"})

    denied = client.post(url, data=body, content_type="application/json")
    assert denied.status_code == 403

    accepted = client.post(
        url,
        data=body,
        content_type="application/json",
        HTTP_X_IMPORT_ACCESS=payload["access_token"],
    )
    assert accepted.status_code == 200
    assert accepted.json()["status_validacao"] == "valido"
    assert arquivo.usuario_id is None
    assert "no-store" in accepted["Cache-Control"]
    assert "private" in accepted["Cache-Control"]


def test_anonymous_temporary_preview_requires_matching_secret(client, upload_file, sample_row):
    upload = client.post(
        reverse("api:importacao-upload-temporario"),
        {"arquivo": upload_file(), "delimitador": ";"},
    )
    assert upload.status_code == 201
    payload = upload.json()
    url = reverse(
        "api:importacao-previa-temporaria",
        kwargs={"pk": payload["id"]},
    )

    denied = client.get(url)
    assert denied.status_code == 403

    accepted = client.get(
        url,
        HTTP_X_IMPORT_ACCESS=payload["access_token"],
    )
    assert accepted.status_code == 200
    result = accepted.json()
    assert result["arquivo_id"] == payload["id"]
    assert result["registros"] == [sample_row]
    assert result["validacao"] == {
        "total_registros": 1,
        "registros_com_alertas": 0,
        "registros_sem_alertas": 1,
        "total_alertas": 0,
        "limite_detalhes": result["limite_previa"],
        "detalhes_limitados": False,
        "alertas_por_linha": [],
    }
    assert "no-store" in accepted["Cache-Control"]
    assert "private" in accepted["Cache-Control"]
    assert accepted["Pragma"] == "no-cache"


def test_temporary_secret_cannot_authorize_a_different_import(client, upload_file):
    first = client.post(
        reverse("api:importacao-upload-temporario"),
        {"arquivo": upload_file(), "delimitador": ";"},
    )
    second = client.post(
        reverse("api:importacao-upload-temporario"),
        {"arquivo": upload_file(filename="outro.csv"), "delimitador": ";"},
    )
    assert first.status_code == 201
    assert second.status_code == 201

    response = client.post(
        reverse(
            "api:importacao-prevalidar-temporaria",
            kwargs={"pk": second.json()["id"]},
        ),
        data=json.dumps({"aba": "Clientes"}),
        content_type="application/json",
        HTTP_X_IMPORT_ACCESS=first.json()["access_token"],
    )

    assert response.status_code == 403


def test_authenticated_upload_endpoint_remains_protected(client, upload_file):
    response = client.post(
        reverse("api:importacao-upload"),
        {"arquivo": upload_file(), "delimitador": ";"},
    )
    assert response.status_code in (401, 403)


@override_settings(ETL_PREVIEW_LIMIT=2)
def test_temporary_validation_alert_details_match_the_returned_preview_sample(
    client, upload_file, sample_row
):
    rows = [
        sample_row,
        {**sample_row, "id_cliente": "2"},
        {**sample_row, "id_cliente": "3", "email": ""},
    ]
    upload = client.post(
        reverse("api:importacao-upload-temporario"),
        {"arquivo": upload_file(rows=rows), "delimitador": ";"},
    )
    assert upload.status_code == 201
    payload = upload.json()

    response = client.get(
        reverse("api:importacao-previa-temporaria", kwargs={"pk": payload["id"]}),
        HTTP_X_IMPORT_ACCESS=payload["access_token"],
    )

    assert response.status_code == 200
    result = response.json()
    assert len(result["registros"]) == 2
    assert result["validacao"]["registros_com_alertas"] == 1
    assert result["validacao"]["total_alertas"] == 1
    assert result["validacao"]["alertas_por_linha"] == []
    assert result["validacao"]["detalhes_limitados"] is True


def test_temporary_preview_reports_empty_required_fields_without_changing_original(
    client, upload_file, sample_row
):
    row = {**sample_row, "email": "   ", "telefone": ""}
    upload = client.post(
        reverse("api:importacao-upload-temporario"),
        {"arquivo": upload_file(rows=[row]), "delimitador": ";"},
    )
    assert upload.status_code == 201
    payload = upload.json()

    response = client.get(
        reverse("api:importacao-previa-temporaria", kwargs={"pk": payload["id"]}),
        HTTP_X_IMPORT_ACCESS=payload["access_token"],
    )

    assert response.status_code == 200
    result = response.json()
    assert result["registros"] == [row]
    assert result["validacao"]["total_registros"] == 1
    assert result["validacao"]["registros_com_alertas"] == 1
    assert result["validacao"]["registros_sem_alertas"] == 0
    assert result["validacao"]["total_alertas"] == 2
    assert result["validacao"]["alertas_por_linha"] == [
        {
            "numero_linha": 1,
            "status": "com_alerta",
            "alertas": [
                {
                    "codigo": "campo_obrigatorio_vazio",
                    "tipo": "alerta",
                    "campo": "telefone",
                    "mensagem": "O campo obrigatório telefone está vazio.",
                },
                {
                    "codigo": "campo_obrigatorio_vazio",
                    "tipo": "alerta",
                    "campo": "email",
                    "mensagem": "O campo obrigatório email está vazio.",
                },
            ],
        }
    ]
    assert result["registros"][0]["telefone"] == ""
    assert result["registros"][0]["email"] == "   "
