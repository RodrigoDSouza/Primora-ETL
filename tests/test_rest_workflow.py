"""HTTP-only business transitions: no forced identity or mocked domain results."""

import hashlib
import json
from types import SimpleNamespace
from uuid import UUID

import pytest
from django.conf import settings as django_settings
from django.contrib.sessions.models import Session

from apps.etl.models import (
    ArquivoImportado,
    ConsultaCEP,
    EventoAuditoria,
    ExecucaoETL,
    RegistroBruto,
)

from .test_exports import records as exported_records
from .test_import_resume_api import (
    endpoint,
    fresh_browser,
    post_json,
    upload,
    workbook_upload,
)
from .test_import_resume_api import rest_browser as rest_browser

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.mark.parametrize("input_format", ["csv", "xlsx"])
def test_complete_http_session_workflow(
    rest_browser, user, upload_file, sample_row, settings, input_format
):
    settings.ETL_CEP_ENABLED = False
    row = {
        **sample_row,
        "cnpj": None,
        "cep": "01001000",
        "telefone": "+5511912345678",
        "email": "fluxo@example.org",
    }
    document = workbook_upload(row) if input_format == "xlsx" else upload_file(rows=[row])
    uploaded = upload(rest_browser, document)
    file_id = uploaded["id"]
    UUID(file_id)
    browser = fresh_browser(rest_browser)
    detail = browser.get(endpoint("importacao-detail", file_id))
    assert detail.status_code == 200
    if input_format == "xlsx":
        assert detail.json()["status_validacao"] == "pendente"
        chosen = detail.json()["abas"][1]
        validation = post_json(browser, "importacao-prevalidar", {"aba": chosen}, file_id)
        assert validation.status_code == 200
        assert validation.json()["status_validacao"] == "valido"
        assert validation.json()["aba_selecionada"] == chosen
    assert browser.get(endpoint("importacao-previa", file_id)).json()["registros"] == []
    # A valid session alone does not bypass CSRF on the first write after upload.
    assert (
        browser.post(
            endpoint("importacao-confirmar", file_id), {}, content_type="application/json"
        ).status_code
        == 403
    )
    confirmed = post_json(browser, "importacao-confirmar", {}, file_id)
    assert confirmed.status_code == 200
    source_id = confirmed.json()["execucao_id"]
    assert confirmed.json()["arquivo_id"] == file_id
    assert confirmed.json()["status"] == "concluido"
    assert len(browser.get(endpoint("importacao-previa", file_id)).json()["registros"]) == 1
    imported = browser.get(endpoint("importacao-detail", file_id)).json()
    assert imported["status_validacao"] == "importado"
    processed = post_json(browser, "importacao-processar", {"reprocessar": False}, file_id)
    assert processed.status_code == 200
    execution_id = processed.json()["id"]
    UUID(execution_id)
    assert execution_id != source_id
    assert processed.json()["arquivo_id"] == file_id
    assert processed.json()["execucao_origem_id"] == source_id
    assert processed.json()["status"] == "concluido_com_alertas"
    assert post_json(browser, "importacao-processar", {}, file_id).json()["id"] == execution_id
    result = browser.get(endpoint("execucao-resultados", execution_id))
    assert result.status_code == 200
    treated = result.json()["results"][0]["tratado"]
    assert treated["execucao_id"] == execution_id
    missing = next(item for item in treated["validacoes"] if item["codigo_regra"] == "CNPJ_AUSENTE")
    validation_id = missing["id"]
    assert isinstance(validation_id, int)
    assert missing["campo"] == "cnpj"
    assert browser.get(endpoint("execucao-pendencias", execution_id)).json()["count"] == 0
    old_gold = browser.get(endpoint("execucao-gold", execution_id))
    assert old_gold.status_code == 200
    old_hash = old_gold.json()["sha256_gold"]
    assert old_gold.json()["indicadores"]["elegiveis"] == 0
    raw_snapshot = list(RegistroBruto.objects.filter(execucao_id=source_id).values())
    snapshot = list(ExecucaoETL.objects.get(pk=execution_id).clientes_tratados.values())
    proposal = post_json(
        browser,
        "validacao-propostas",
        {"valores_propostos": {"cnpj": "12ABC34501DE35"}},
        validation_id,
    )
    assert proposal.status_code == 200
    pending_id = proposal.json()["id"]
    UUID(pending_id)
    assert proposal.json()["execucao_id"] == execution_id
    assert proposal.json()["validacao_origem"]["id"] == validation_id
    assert proposal.json()["cliente_id"] == treated["id"]
    assert proposal.json()["registro_bruto_id"] == result.json()["results"][0]["id"]
    pending_list = browser.get(endpoint("execucao-pendencias", execution_id))
    assert pending_list.json()["results"][0]["id"] == pending_id
    decision = post_json(
        browser,
        "pendencia-decisoes",
        {"resultado": "aprovada", "justificativa": "Conferência sintética no fluxo HTTP."},
        pending_id,
    )
    assert decision.status_code == 200
    decision_id = decision.json()["id"]
    UUID(decision_id)
    assert decision.json()["pendencia_id"] == pending_id
    assert decision.json()["usuario"]["id"] == user.pk
    decision_event_id = decision.json()["evento_id"]
    assert (
        browser.get(endpoint("pendencia-detail", pending_id)).json()["decisao"]["id"] == decision_id
    )
    gold = browser.get(endpoint("execucao-gold", execution_id))
    assert gold.status_code == 200
    current_hash = gold.json()["sha256_gold"]
    assert current_hash != old_hash
    assert gold.json()["indicadores"]["elegiveis"] == 1
    assert gold.json()["results"][0]["valores_efetivos"]["cnpj"] == "12ABC34501DE35"
    assert list(RegistroBruto.objects.filter(execucao_id=source_id).values()) == raw_snapshot
    assert list(ExecucaoETL.objects.get(pk=execution_id).clientes_tratados.values()) == snapshot
    assert not ConsultaCEP.objects.exists()
    export_body = {"formato": "json", "sha256_gold": old_hash, "somente_elegiveis": True}
    stale = post_json(browser, "execucao-exportacoes", export_body, execution_id)
    assert stale.status_code == 409
    assert stale.json()["erro"]["codigo"] == "referencia_desatualizada"
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()
    receipt_ids = set()
    for format in ("csv", "xlsx", "json"):
        response = post_json(
            browser,
            "execucao-exportacoes",
            {**export_body, "formato": format, "sha256_gold": current_hash},
            execution_id,
        )
        assert response.status_code == 200
        assert response.headers["X-Gold-SHA256"] == current_hash
        assert response.headers["X-Conteudo-SHA256"] == hashlib.sha256(response.content).hexdigest()
        assert response.headers["Content-Length"] == str(len(response.content))
        assert response.headers["X-Registros-Exportados"] == "1"
        assert format in response.headers["Content-Disposition"]
        rows = exported_records(SimpleNamespace(conteudo=response.content), format)
        assert len(rows) == 1
        assert rows[0]["cnpj"] == "12ABC34501DE35"
        assert rows[0]["id_cliente"] == row["id_cliente"]
        receipt_id = response.headers["X-Exportacao-Id"]
        receipt_ids.add(receipt_id)
        receipt = EventoAuditoria.objects.get(pk=receipt_id)
        assert str(receipt.execucao_id) == execution_id
        assert str(receipt.arquivo_id) == file_id
        assert receipt.usuario_iniciador_id == user.pk
        assert receipt.metadados["sha256_gold"] == current_hash
        assert receipt.metadados["sha256_conteudo"] == hashlib.sha256(response.content).hexdigest()
        if format == "json":
            assert json.loads(response.content)["sha256_gold"] == current_hash
    assert len(receipt_ids) == 3
    audit = browser.get(endpoint("auditoria-eventos"), {"arquivo": file_id})
    assert audit.status_code == 200
    events = audit.json()["results"]
    assert {
        "arquivo_recebido",
        "importacao_confirmada",
        "tratamento_iniciado",
        "tratamento_concluido",
        "correcao_aprovada",
        "exportacao_gerada",
    } <= {event["operacao"] for event in events}
    assert receipt_ids | {decision_event_id} <= {event["id"] for event in events}
    event_detail = browser.get(endpoint("auditoria-evento-detail", decision_event_id))
    assert event_detail.status_code == 200
    assert event_detail.json()["usuario_decisor"]["id"] == user.pk
    assert browser.get(endpoint("auditoria-execucoes"), {"arquivo": file_id}).json()["count"] == 2
    assert browser.get(endpoint("execucao-detail", execution_id)).json()["arquivo"]["id"] == file_id
    stale_browser = fresh_browser(browser)
    session_key = browser.cookies[django_settings.SESSION_COOKIE_NAME].value
    event_count = EventoAuditoria.objects.count()
    assert post_json(browser, "auth-logout", {}).status_code == 204
    assert not Session.objects.filter(session_key=session_key).exists()
    for client in (browser, stale_browser):
        for name, pk in (
            ("auth-me", None),
            ("importacao-detail", file_id),
            ("execucao-resultados", execution_id),
            ("pendencia-detail", pending_id),
            ("execucao-gold", execution_id),
            ("auditoria-eventos", None),
        ):
            assert client.get(endpoint(name, pk)).status_code == 403
    assert EventoAuditoria.objects.count() == event_count
    assert ArquivoImportado.objects.get(pk=file_id).status_validacao == "importado"
