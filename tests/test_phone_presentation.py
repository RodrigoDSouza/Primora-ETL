"""Phone display stays local, escaped, and independent of persisted ETL values."""

from html.parser import HTMLParser

import pytest
from django.db import connection
from django.template import Context, Template
from django.urls import reverse
from django.utils.html import escape

from apps.etl.models import AlteracaoAuditada, ClienteTratado, ExecucaoETL
from apps.etl.presentation import format_phone
from apps.etl.services.normalization import RULE_VERSION
from apps.etl.services.processing import process_import

from . import test_processing as processing_fixtures

imported_factory = processing_fixtures.imported_factory
treatment_row = processing_fixtures.treatment_row


class TableRows(HTMLParser):
    """Read visible cell text from one class of table, including disclosure text."""

    def __init__(self, html, table_class):
        super().__init__()
        self.table_class = table_class
        self.selected = False
        self.rows = []
        self.row = None
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.selected = self.table_class in dict(attrs).get("class", "").split()
        elif self.selected and tag == "tr":
            self.row = []
        elif self.row is not None and tag in {"th", "td"}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table":
            self.selected = False


@pytest.mark.parametrize(
    ("stored", "display"),
    [
        ("+5561999991234", "(61) 99999-1234"),
        ("+556133331234", "(61) 3333-1234"),
        ("+442083661177", "+44 20 8366 1177"),
        ("+12025550123", "+1 202-555-0123"),
        ("+80012345678", "+800 1234 5678"),
    ],
)
def test_phone_formatter_and_template_filter_display_valid_e164(stored, display):
    assert format_phone(stored) == display
    template = Template("{% load etl_display %}{{ phone|telefone_apresentacao }}")
    assert template.render(Context({"phone": stored})) == display


@pytest.mark.parametrize(
    "stored",
    [
        "+99912345",
        "+55611234",
        "+556187654321",  # An old mobile number must not gain a ninth digit.
        "3333-1234",
        "99999-1234",
        "999991234",
        "telefone inválido",
        "(61) 99999-1234",
        "5561999991234",
        "005561999991234",
        " +5561999991234 ",
        "+55 (61) 99999-1234",
        "+5561999991234 ramal 2",
        "+５５６１９９９９９１２３４",
        "+5506133331234",  # The parser silently strips this extra trunk zero.
        "+55061999991234",
        " ",
    ],
)
def test_phone_formatter_preserves_invalid_incomplete_and_noncanonical_values(stored):
    assert format_phone(stored) == stored


@pytest.mark.parametrize("stored", [None, ""])
def test_phone_formatter_and_filter_handle_missing_values(stored):
    assert format_phone(stored) == ""
    template = Template("{% load etl_display %}{{ phone|telefone_apresentacao }}")
    assert template.render(Context({"phone": stored})) == ""


@pytest.mark.parametrize(("stored", "display"), [(None, "∅"), ("", "")])
def test_phone_display_template_distinguishes_null_from_empty_text(stored, display):
    template = Template('{% include "etl/includes/phone_value.html" with value=phone only %}')
    assert template.render(Context({"phone": stored})).rstrip("\r\n") == display


def test_phone_filter_keeps_django_autoescaping_for_invalid_input():
    hostile = '<script>alert("telefone")</script>'
    template = Template("{% load etl_display %}{{ phone|telefone_apresentacao }}")
    assert template.render(Context({"phone": hostile})) == escape(hostile)


def test_phone_presentation_does_not_access_network(monkeypatch):
    import socket

    def reject_network(*args, **kwargs):
        raise AssertionError("A apresentação de telefone deve usar apenas metadados locais.")

    monkeypatch.setattr(socket, "create_connection", reject_network)
    monkeypatch.setattr(socket, "getaddrinfo", reject_network)
    assert format_phone("+5561999991234") == "(61) 99999-1234"
    assert format_phone("+442083661177") == "+44 20 8366 1177"


@pytest.mark.django_db
def test_phone_display_preserves_postgresql_e164_originals_and_audit(
    authenticated_client, imported_factory, treatment_row, user
):
    cases = [
        ("(61) 99999-1234", "+5561999991234", "(61) 99999-1234"),
        ("(61) 3333-1234", "+556133331234", "(61) 3333-1234"),
        ("+44 20 8366 1177", "+442083661177", "+44 20 8366 1177"),
        ("3333-1234", "3333-1234", "3333-1234"),
        ("telefone inválido", "telefone inválido", "telefone inválido"),
        (None, None, "∅"),
        ("", None, "∅"),
    ]
    rows = [
        {**treatment_row, "id_cliente": f"TEL{index}", "telefone": original}
        for index, (original, _, _) in enumerate(cases)
    ]
    arquivo, source = imported_factory(rows=rows)
    with arquivo.arquivo.open("rb") as document:
        original_file = document.read()
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    clients = list(execution.clientes_tratados.all())
    assert connection.vendor == "postgresql"
    assert execution.versao_regras == RULE_VERSION == "2.0.2"
    assert [client.telefone for client in clients] == [stored for _, stored, _ in cases]
    assert all(not client.validacoes.filter(campo="telefone").exists() for client in clients[:3])
    assert clients[3].validacoes.filter(codigo_regra="TELEFONE_DDD_OU_TAMANHO").exists()
    assert clients[4].validacoes.filter(codigo_regra="TELEFONE_FORMATO_INVALIDO").exists()
    before_clients = list(execution.clientes_tratados.order_by("pk").values())
    before_audit = list(execution.alteracoes.order_by("pk").values())
    before_issues = list(execution.validacoes.order_by("pk").values())
    before_execution = ExecucaoETL.objects.filter(pk=execution.pk).values().get()
    before_raw = list(source.registros.order_by("numero_linha").values())

    response = authenticated_client.get(reverse("etl:processing", args=[arquivo.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    comparison = [
        cells
        for cells in TableRows(html, "comparison-table").rows
        if cells[0].startswith("Telefone")
    ]
    assert len(comparison) == len(cases)
    for cells, (original, stored, display) in zip(comparison, cases, strict=True):
        assert cells[1] == ("∅" if original is None else original)
        assert cells[2].startswith(display)
        if stored is not None and stored != display:
            assert "Valor armazenado" in cells[2]
            assert stored in cells[2]
        else:
            assert "Valor armazenado" not in cells[2]

    phone_audit = [cells for cells in TableRows(html, "audit-table").rows if cells[0] == "telefone"]
    assert len(phone_audit) == 4  # Three normalizations and empty text converted to null.
    for cells, (original, stored, display) in zip(phone_audit[:3], cases[:3], strict=True):
        assert cells[1] == original
        assert cells[2].startswith(display)
        assert "Valor armazenado" in cells[2]
        assert stored in cells[2]
    assert phone_audit[-1][1] == ""
    assert phone_audit[-1][2] == "∅"
    fields = list(response.context["page_obj"])[0]["fields"]
    phone_field = next(field for field in fields if field["name"] == "telefone")
    assert phone_field["treated"] == "+5561999991234"
    assert phone_field["original"] == "(61) 99999-1234"

    assert list(execution.clientes_tratados.order_by("pk").values()) == before_clients
    assert list(execution.alteracoes.order_by("pk").values()) == before_audit
    assert list(execution.validacoes.order_by("pk").values()) == before_issues
    assert ExecucaoETL.objects.filter(pk=execution.pk).values().get() == before_execution
    assert list(source.registros.order_by("numero_linha").values()) == before_raw
    assert [row["dados_originais"] for row in before_raw] == rows
    with arquivo.arquivo.open("rb") as document:
        assert document.read() == original_file


@pytest.mark.django_db
def test_invalid_phone_is_escaped_in_comparison_and_audit(
    authenticated_client, imported_factory, treatment_row, user
):
    hostile = '<script>alert("telefone")</script>'
    original = f"  {hostile}  "
    arquivo, _ = imported_factory(rows=[{**treatment_row, "telefone": original}])
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    response = authenticated_client.get(reverse("etl:processing", args=[arquivo.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    assert hostile not in html
    assert escape(hostile) in html
    change = execution.alteracoes.get(campo="telefone")
    assert change.valor_original == original
    assert change.valor_tratado == hostile
    assert execution.clientes_tratados.get().telefone == hostile


@pytest.mark.django_db
def test_admin_shows_formatted_phone_and_exact_stored_value_without_editing(
    client, django_user_model, imported_factory, treatment_row, user
):
    admin_user = django_user_model.objects.create_superuser(
        username="phone-admin", password="senha-administrador-sintetica-123"
    )
    client.force_login(admin_user)
    original = "+55 (61) 99999-1234"
    arquivo, _ = imported_factory(rows=[{**treatment_row, "telefone": original}])
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    treated = execution.clientes_tratados.get()
    audit = treated.alteracoes.get(campo="telefone")
    for route, obj in [
        ("admin:etl_clientetratado_change", treated),
        ("admin:etl_alteracaoauditada_change", audit),
    ]:
        response = client.get(reverse(route, args=[obj.pk]))
        assert response.status_code == 200
        html = response.content.decode()
        assert "(61) 99999-1234" in html
        assert "+5561999991234" in html
        assert response.context["has_change_permission"] is False
    assert ClienteTratado.objects.get(pk=treated.pk).telefone == "+5561999991234"
    audit = AlteracaoAuditada.objects.get(pk=audit.pk)
    assert audit.valor_original == original
    assert audit.valor_tratado == "+5561999991234"
