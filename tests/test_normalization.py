"""Pure rule tests with independent official vectors and no network/database."""

import copy
import socket
from datetime import date, datetime

import pytest

from apps.etl.services.normalization import RULE_VERSION, calculate_cnpj_digits, normalize_records
from apps.etl.services.reference_data import UF_NAMES


@pytest.fixture
def clean_record():
    return {
        "id_cliente": "00017",
        "razao_social": "Empresa de Teste Ltda.",
        "cnpj": "11444777000161",
        "telefone": "+551133334444",
        "email": "Cliente@example.com",
        "bairro_informado": "Guará II",
        "cep": "01001000",
        "cidade": "Brasília",
        "uf": "DF",
        "data_cadastro": "2026-02-01",
        "vendedor_responsavel": "Vendedor Novo",
    }


def normalized(record, **updates):
    return normalize_records([{**record, **updates}])[0]


def codes(result, column=None):
    return {issue.code for issue in result.issues if column is None or issue.field == column}


@pytest.mark.parametrize(
    ("received", "expected"),
    [
        ("11.444.777/0001-61", "11444777000161"),
        ("04.252.011/0001-10", "04252011000110"),
        # Receita Federal/SERPRO official worked example: ASCII-48, sums 459/424.
        ("12.ABC.345/01DE-35", "12ABC34501DE35"),
        (" 12.abc.345/01de-35 ", "12ABC34501DE35"),
    ],
)
def test_numeric_and_official_alphanumeric_cnpj_vectors(clean_record, received, expected):
    result = normalized(clean_record, cnpj=received)
    assert result.values["cnpj"] == expected
    assert result.values["status_cnpj"] == "valido"
    assert not codes(result, "cnpj")


def test_official_cnpj_digit_vector_is_not_derived_from_validator():
    assert calculate_cnpj_digits("12ABC34501DE") == "35"
    assert calculate_cnpj_digits("114447770001") == "61"
    assert calculate_cnpj_digits("042520110001") == "10"


@pytest.mark.parametrize(
    "base", ["12ABC34501De", "12ABC34501D", "12ABC34501DÉ", "１２ABC34501DE", None]
)
def test_digit_calculator_rejects_noncanonical_bases(base):
    with pytest.raises(ValueError):
        calculate_cnpj_digits(base)


@pytest.mark.parametrize("received", ["11444777000162", "12ABC34501DE36"])
def test_invalid_cnpj_check_digit_is_a_non_blocking_alert(clean_record, received):
    result = normalized(clean_record, cnpj=received)
    assert result.values["status_cnpj"] == "verificador_invalido"
    assert result.values["cnpj"] == received
    assert result.values["status_qualidade"] == "com_alertas"
    issue = next(issue for issue in result.issues if issue.code == "CNPJ_VERIFICADOR_INVALIDO")
    assert issue.severity == "alerta"
    assert codes(result, "cnpj")


@pytest.mark.parametrize("received", ["00000000000000", "11111111111111"])
def test_repeated_digit_cnpj_remains_blocking(clean_record, received):
    result = normalized(clean_record, cnpj=received)
    assert result.values["status_cnpj"] == "verificador_invalido"
    assert result.values["cnpj"] == received
    assert result.values["status_qualidade"] == "invalido"
    issue = next(issue for issue in result.issues if issue.code == "CNPJ_SEQUENCIA_REPETIDA")
    assert issue.severity == "erro"


@pytest.mark.parametrize(
    "received",
    [
        "12ABC34501DE3A",
        "12ABC34501DE",
        "12ABC34501Dß35",
        "１２ABC34501DE35",
        "12 ABC34501DE35",
        "12ABC34501DE:35",
    ],
)
def test_invalid_cnpj_structure_is_not_repaired_by_removing_unknown_characters(
    clean_record, received
):
    result = normalized(clean_record, cnpj=received)
    assert result.values["status_cnpj"] == "estrutura_invalida"
    if len(received) > 14:
        assert codes(result, "cnpj") == {"CNPJ_EXCEDE_LIMITE"}
        assert result.values["cnpj"] is None
    else:
        assert codes(result, "cnpj") == {"CNPJ_ESTRUTURA_INVALIDA"}
        assert result.values["cnpj"] == received


def test_overlong_cnpj_has_null_typed_value_and_audit_keeps_original(clean_record):
    original = "12345678901234567890"
    result = normalized(clean_record, cnpj=original)
    assert result.values["cnpj"] is None
    assert codes(result, "cnpj") == {"CNPJ_EXCEDE_LIMITE"}
    assert len([issue for issue in result.issues if issue.field == "cnpj"]) == 1
    change = next(change for change in result.changes if change.field == "cnpj")
    assert change.original == original
    assert change.treated is None


@pytest.mark.parametrize("received", [None, "", "  "])
def test_missing_cnpj_classification(clean_record, received):
    result = normalized(clean_record, cnpj=received)
    assert result.values["cnpj"] is None
    assert result.values["status_cnpj"] == "ausente"
    assert "CNPJ_AUSENTE" in codes(result, "cnpj")
    issue = next(issue for issue in result.issues if issue.code == "CNPJ_AUSENTE")
    assert issue.severity == "erro"


def test_names_ids_and_sellers_preserve_semantics_and_zeros(clean_record):
    result = normalized(
        clean_record,
        id_cliente="  00017-A  ",
        razao_social="  A & B   Distribuição\tS.A.  ",
        vendedor_responsavel="  Nova   Vendedora  ",
    )
    assert result.values["id_cliente"] == "00017-A"
    assert result.values["razao_social"] == "A & B Distribuição S.A."
    assert result.values["vendedor_responsavel"] == "Nova Vendedora"
    assert not codes(result, "vendedor_responsavel")


def test_duplicate_ids_are_reported_on_every_row_inside_current_batch(clean_record):
    results = normalize_records(
        [
            clean_record,
            {**clean_record, "id_cliente": " 00017 ", "email": "outro@example.com"},
            {**clean_record, "id_cliente": "00018", "email": "terceiro@example.com"},
        ]
    )
    assert len(results) == 3
    assert ["ID_DUPLICADO" in codes(result) for result in results] == [True, True, False]
    assert "ID_DUPLICADO" not in codes(normalized(clean_record))


@pytest.mark.parametrize(
    ("received", "expected"),
    [
        ("(11) 3333-4444", "+551133334444"),
        ("+55 (11) 3333-4444", "+551133334444"),
        ("551133334444", "+551133334444"),
        ("11 98765-4321", "+5511987654321"),
        ("55 98765-4321", "+5555987654321"),
        ("+44 20 8366 1177", "+442083661177"),
        ("00442083661177", "+442083661177"),
    ],
)
def test_fixed_mobile_ddd_and_explicit_international_phone(clean_record, received, expected):
    result = normalized(clean_record, telefone=received)
    assert result.values["telefone"] == expected
    assert not codes(result, "telefone")


@pytest.mark.parametrize(
    "received",
    [
        "3333-4444",
        "(11) 8765-4321",
        "(00) 3333-4444",
        "+999 12345",
        "11 3333-4444 ramal 2",
        "１１３３３３４４４４",
        "01133334444",
    ],
)
def test_phone_never_invents_ninth_digit_ddd_or_strips_unknown_content(clean_record, received):
    result = normalized(clean_record, telefone=received)
    assert result.values["telefone"] == received
    assert codes(result, "telefone")


@pytest.mark.parametrize(
    ("received", "expected"),
    [
        (" Cliente@EXAMPLE.COM ", "Cliente@example.com"),
        ("Pessoa@bücher.de", "Pessoa@bücher.de"),
        ("Pessoa@xn--bcher-kva.de", "Pessoa@bücher.de"),
    ],
)
def test_email_normalizes_domain_and_preserves_local_part_without_dns(
    clean_record, monkeypatch, received, expected
):
    def no_network(*args, **kwargs):
        raise AssertionError("A validação sintática não pode consultar a rede")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    result = normalized(clean_record, email=received)
    assert result.values["email"] == expected
    assert not codes(result, "email")


@pytest.mark.parametrize(
    "received",
    ["a@@example.com", "a b@example.com", "sem-arroba", "a@localhost", "a@example.invalid"],
)
def test_invalid_email_remains_available_and_is_reported(clean_record, received):
    result = normalized(clean_record, email=received)
    assert result.values["email"] == received
    assert "EMAIL_SINTAXE_INVALIDA" in codes(result)


def test_duplicate_email_is_only_an_alert_without_exclusion_or_local_case_change(clean_record):
    results = normalize_records(
        [clean_record, {**clean_record, "id_cliente": "00018", "email": "cliente@EXAMPLE.COM"}]
    )
    assert len(results) == 2
    assert [result.values["email"] for result in results] == [
        "Cliente@example.com",
        "cliente@example.com",
    ]
    assert all("EMAIL_DUPLICADO" in codes(result) for result in results)
    assert all(result.values["status_qualidade"] == "com_alertas" for result in results)


@pytest.mark.parametrize("received", ["01.001-000", " 01001 000\t", "01001000"])
def test_cep_preserves_leading_zero_and_never_claims_existence(clean_record, received):
    result = normalized(clean_record, cep=received)
    assert result.values["cep"] == "01001000"
    assert result.values["status_cep"] == "formato_valido_nao_consultado"
    assert not codes(result, "cep")


@pytest.mark.parametrize(
    ("received", "status", "issue"),
    [
        (None, "ausente", "CEP_AUSENTE"),
        ("", "ausente", "CEP_AUSENTE"),
        ("00000-000", "valor_zerado", "CEP_ZERADO"),
        ("7192A-750", "formato_invalido", "CEP_FORMATO_INVALIDO"),
        ("7192675", "formato_invalido", "CEP_FORMATO_INVALIDO"),
        ("71926750!", "formato_invalido", "CEP_FORMATO_INVALIDO"),
        ("\n01001000", "formato_invalido", "CEP_FORMATO_INVALIDO"),
        ("\u00a001001000", "formato_invalido", "CEP_FORMATO_INVALIDO"),
    ],
)
def test_cep_absent_zero_or_invalid_is_not_completed_or_enriched(
    clean_record, received, status, issue
):
    result = normalized(clean_record, cep=received)
    assert result.values["status_cep"] == status
    assert issue in codes(result)


@pytest.mark.parametrize(
    ("received", "detailed", "group"),
    [
        ("guara i", "Guará I", "Guará"),
        ("GUARÁ II", "Guará II", "Guará"),
        ("Guará", "Guará", "Guará"),
        ("AGUAS CLARAS", "Águas Claras", "Águas Claras"),
        ("Águas Claras Norte", "Norte (Águas Claras)", "Águas Claras"),
        ("Norte (Aguas Claras)", "Norte (Águas Claras)", "Águas Claras"),
        ("Águas Claras (Sul)", "Sul (Águas Claras)", "Águas Claras"),
        ("Águas Claras Sul", "Sul (Águas Claras)", "Águas Claras"),
        ("taguatinga norte", "Taguatinga Norte", "Taguatinga"),
        ("Taguatinga Sul", "Taguatinga Sul", "Taguatinga"),
        ("Taguatinga/DF", "Taguatinga", "Taguatinga"),
        ("V. Pires", "Vicente Pires", "Vicente Pires"),
    ],
)
def test_geography_preserves_subdivision_with_explicit_df_reference(
    clean_record, received, detailed, group
):
    result = normalized(clean_record, bairro_informado=received, cep=None)
    assert result.values["bairro_informado"] == detailed
    assert result.values["bairro_agrupamento"] == group
    assert not codes(result, "bairro_informado")


def test_grouping_never_splits_unspecified_neighborhood(clean_record):
    result = normalized(clean_record, bairro_informado="Guará")
    assert result.values["bairro_informado"] == "Guará"
    assert result.values["bairro_agrupamento"] == "Guará"


@pytest.mark.parametrize(
    ("city", "uf"), [("São Paulo", "SP"), ("São Paulo", "DF"), ("Brasília", None)]
)
def test_df_aliases_are_not_imposed_on_other_or_inconsistent_localities(clean_record, city, uf):
    result = normalized(clean_record, cidade=city, uf=uf, bairro_informado="  V. Pires ")
    assert result.values["bairro_informado"] == "V. Pires"
    assert result.values["bairro_agrupamento"] == "V. Pires"
    assert "BAIRRO_CONTEXTO_NAO_CONFIRMADO" in codes(result)


def test_unknown_neighborhood_and_new_city_are_preserved_without_title_guessing(clean_record):
    result = normalized(
        clean_record,
        cidade="  Nova   Cidade ",
        uf="SP",
        bairro_informado="  Setor XPTO   II / Leste ",
    )
    assert result.values["cidade"] == "Nova Cidade"
    assert result.values["bairro_informado"] == "Setor XPTO II / Leste"
    assert result.values["bairro_agrupamento"] == "Setor XPTO II / Leste"
    change = next(change for change in result.changes if change.field == "bairro_informado")
    assert change.rule_code == "BAIRRO_ESPACOS"


@pytest.mark.parametrize(("acronym", "full_name"), list(UF_NAMES.items()))
def test_all_twenty_seven_ufs_have_local_acronym_and_name_reference(
    clean_record, acronym, full_name
):
    for received in (acronym.lower(), f" {full_name} "):
        result = normalized(clean_record, uf=received, bairro_informado="Centro")
        assert result.values["uf"] == acronym
        assert not codes(result, "uf")


@pytest.mark.parametrize("received", ["XX", "Distrito Inexistente", "śp", "DFF"])
def test_invalid_uf_is_reported_without_inventing_or_truncating_code(clean_record, received):
    result = normalized(clean_record, uf=received)
    assert "UF_INVALIDA" in codes(result)
    assert result.values["uf"] == received.translate(
        str.maketrans("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    )


@pytest.mark.parametrize(
    ("received", "expected"),
    [
        ("sao paulo", "São Paulo"),
        ("brasilia", "Brasília"),
        ("joao pessoa", "João Pessoa"),
        ("Cidade Nova", "Cidade Nova"),
    ],
)
def test_city_only_uses_known_spellings_and_never_defaults_to_brasilia(
    clean_record, received, expected
):
    result = normalized(clean_record, cidade=received, bairro_informado="Centro")
    assert result.values["cidade"] == expected


@pytest.mark.parametrize(
    "received",
    [
        "2026-02-01",
        "01/02/2026",
        "01-02-2026",
        "1-fev-2026",
        "01/fev./2026",
        "1 fevereiro 2026",
        "2026-02-01T00:00:00",
        datetime(2026, 2, 1, 12, 30),
        date(2026, 2, 1),
    ],
)
def test_explicit_dates_are_typed_without_day_month_guessing(clean_record, received):
    result = normalized(clean_record, data_cadastro=received)
    assert result.values["data_cadastro"] == date(2026, 2, 1)
    assert not codes(result, "data_cadastro")


def test_ambiguous_numeric_day_month_uses_declared_brazilian_order(clean_record):
    result = normalized(clean_record, data_cadastro="08/01/2022")
    assert result.values["data_cadastro"] == date(2022, 1, 8)


@pytest.mark.parametrize(
    ("received", "expected"),
    [
        ("Dec 24, 2023", date(2023, 12, 24)),
        ("Aug 18, 2022", date(2022, 8, 18)),
        ("Feb 28, 2023", date(2023, 2, 28)),
        ("jul 21, 2022", date(2022, 7, 21)),
        ("Feb 18, 2022", date(2022, 2, 18)),
        ("Apr 3, 2025", date(2025, 4, 3)),
        ("Dec 16, 2023", date(2023, 12, 16)),
        ("nov 19, 2021", date(2021, 11, 19)),
        ("  AUG\t18,\t2022  ", date(2022, 8, 18)),
        ("março 2, 2023", date(2023, 3, 2)),
        ("Feb. 29,2024", date(2024, 2, 29)),
        ("Sept 1, 2023", date(2023, 9, 1)),
    ],
)
def test_named_month_first_dates_preserve_original_and_audit_explicit_rule(
    clean_record, received, expected
):
    record = {**clean_record, "data_cadastro": received}
    before = copy.deepcopy(record)
    result = normalize_records([record])[0]
    assert result.values["data_cadastro"] == expected
    assert not codes(result, "data_cadastro")
    assert record == before
    change = next(change for change in result.changes if change.field == "data_cadastro")
    assert change.original == received
    assert change.treated == expected.isoformat()
    assert change.rule_code == "DATA_MES_NOME_INICIAL"
    assert change.rule_version == RULE_VERSION == "2.0.3"


@pytest.mark.parametrize(
    "months",
    [
        "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
        "January February March April May June July August September October November December".split(),
        "jan fev mar abr mai jun jul ago set out nov dez".split(),
        "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(),
    ],
)
def test_all_english_and_portuguese_month_names_follow_fixed_vocabulary(clean_record, months):
    for month_number, month in enumerate(months, start=1):
        result = normalized(clean_record, data_cadastro=f"{month.upper()} 3, 2024")
        assert result.values["data_cadastro"] == date(2024, month_number, 3)
        assert not codes(result, "data_cadastro")


@pytest.mark.parametrize(
    ("received", "issue"),
    [
        ("Feb 29, 2023", "DATA_INVALIDA"),
        ("Feb 30, 2024", "DATA_INVALIDA"),
        ("Apr 31, 2024", "DATA_INVALIDA"),
        ("Aug 0, 2022", "DATA_INVALIDA"),
        ("Aug 32, 2022", "DATA_INVALIDA"),
        ("Aug 18, 0000", "DATA_INVALIDA"),
        ("Smarch 18, 2022", "DATA_FORMATO_NAO_SUPORTADO"),
        ("Aug 18 2022", "DATA_FORMATO_NAO_SUPORTADO"),
        ("Aug18, 2022", "DATA_FORMATO_NAO_SUPORTADO"),
        ("Aug 18, 22", "DATA_FORMATO_NAO_SUPORTADO"),
        ("Aug 18th, 2022", "DATA_FORMATO_NAO_SUPORTADO"),
        ("Aug ١٨, 2022", "DATA_FORMATO_NAO_SUPORTADO"),
        ("Aug\n18, 2022", "DATA_FORMATO_NAO_SUPORTADO"),
        ("Aug 18, 2022 trailing", "DATA_FORMATO_NAO_SUPORTADO"),
        ("08/18/2022", "DATA_INVALIDA"),
    ],
)
def test_month_first_dates_reject_invalid_calendar_and_never_guess_numeric_order(
    clean_record, received, issue
):
    result = normalized(clean_record, data_cadastro=received)
    assert result.values["data_cadastro"] is None
    assert issue in codes(result, "data_cadastro")


def test_previous_date_formats_keep_their_audit_rule(clean_record):
    for received in ("2026-02-01", "01/02/2026", "01-02-2026", "1-fev-2026", "2026-02-01T00:00:00"):
        result = normalized(clean_record, data_cadastro=received)
        assert result.values["data_cadastro"] == date(2026, 2, 1)
        change = next(change for change in result.changes if change.field == "data_cadastro")
        assert change.rule_code == "DATA_FORMATO_EXPLICITO"
        assert change.rule_version == "2.0.3"


@pytest.mark.parametrize(
    ("received", "issue"),
    [
        ("31/02/2026", "DATA_INVALIDA"),
        ("02/13/2026", "DATA_INVALIDA"),
        ("02/03/04", "DATA_AMBIGUA"),
        ("2026/02/01", "DATA_FORMATO_NAO_SUPORTADO"),
        ("amanhã", "DATA_FORMATO_NAO_SUPORTADO"),
        (45000, "TIPO_INVALIDO"),
        ({"data": "2026-02-01"}, "TIPO_INVALIDO"),
    ],
)
def test_invalid_ambiguous_and_excel_serial_dates_are_not_inferred(clean_record, received, issue):
    result = normalized(clean_record, data_cadastro=received)
    assert result.values["data_cadastro"] is None
    assert issue in codes(result, "data_cadastro")


def test_nulls_do_not_drop_row_or_create_nan_or_fake_fields(clean_record):
    original = dict.fromkeys(clean_record)
    result = normalize_records([original])[0]
    assert all(result.values[column] is None for column in original)
    assert result.values["bairro_agrupamento"] is None
    assert result.values["status_cnpj"] == "ausente"
    assert result.values["status_cep"] == "ausente"
    assert "ID_AUSENTE" in codes(result)
    assert "DATA_AUSENTE" in codes(result)
    assert not result.changes


@pytest.mark.parametrize(
    "column", ["razao_social", "email", "cidade", "uf", "bairro_informado", "vendedor_responsavel"]
)
def test_nested_values_are_alerted_instead_of_stringified(clean_record, column):
    raw_value = {"nested": ["  original  ", None]}
    record = {**clean_record, column: raw_value}
    before = copy.deepcopy(record)
    result = normalize_records([record])[0]
    assert result.values[column] is None
    assert "TIPO_INVALIDO" in codes(result, column)
    assert record == before
    change = next(change for change in result.changes if change.field == column)
    assert change.original == raw_value
    assert change.treated is None
    raw_value["nested"].append("changed by caller")
    assert change.original == before[column]


def test_audit_preserves_original_values_dates_versions_and_derived_group(clean_record):
    record = {
        **clean_record,
        "razao_social": "  Empresa   de Teste Ltda. ",
        "cnpj": "12.abc.345/01de-35",
        "bairro_informado": "Guara II",
    }
    before = copy.deepcopy(record)
    result = normalize_records([record])[0]
    assert record == before
    changes = {change.field: change for change in result.changes}
    assert changes["razao_social"].original == before["razao_social"]
    assert changes["razao_social"].treated == "Empresa de Teste Ltda."
    assert changes["cnpj"].original == before["cnpj"]
    assert changes["cnpj"].treated == "12ABC34501DE35"
    assert changes["data_cadastro"].treated == "2026-02-01"
    assert changes["bairro_agrupamento"].original is None
    assert changes["bairro_agrupamento"].treated == "Guará"
    assert all(change.rule_version == RULE_VERSION for change in changes.values())
    assert len(changes) == len(result.changes)


def test_result_is_deterministic_ordered_and_extra_raw_columns_untouched(clean_record):
    original = [
        {**clean_record, "id_cliente": "00001", "extra": {"secret": "raw only"}},
        {**clean_record, "id_cliente": "00002", "email": "outro@example.com"},
    ]
    before = copy.deepcopy(original)
    first, second = normalize_records(original), normalize_records(original)
    assert first == second
    assert [result.values["id_cliente"] for result in first] == ["00001", "00002"]
    assert original == before
    assert all("extra" not in result.values for result in first)
    assert normalize_records([]) == []
