"""Deterministic local rules for Bronze -> treated records.

No ORM writes, DNS queries, HTTP requests or in-place edits occur here. The
caller persists results and audit events in a transaction. Rule changes require
a version bump and regression tests.
"""

import copy
import re
import string
from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd
import phonenumbers
from email_validator import EmailNotValidError, validate_email

from .readers import REQUIRED_COLUMNS
from .reference_data import (
    CITY_SPELLINGS,
    DF_NEIGHBORHOODS,
    MONTH_FIRST_MONTHS,
    PORTUGUESE_MONTHS,
    SELLER_EQUIVALENCES,
    UF_BY_NAME,
    UF_NAMES,
    comparison_key,
)

RULE_VERSION = "2.0.3"
_MONTH_FIRST_DATE = re.compile(r"([A-Za-zÀ-ÖØ-öø-ÿ]+)\.?[ \t]+([0-9]{1,2}),[ \t]*([0-9]{4})")
_ASCII_UPPER = str.maketrans(string.ascii_lowercase, string.ascii_uppercase)
_CNPJ_STRUCTURE = re.compile(r"[A-Z0-9]{12}[0-9]{2}\Z", flags=re.ASCII)
_CNPJ_FIRST_WEIGHTS = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
_CNPJ_SECOND_WEIGHTS = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)


@dataclass
class Change:
    field: str
    original: object
    treated: object
    rule_code: str
    rule_version: str = RULE_VERSION


@dataclass
class Issue:
    field: str
    code: str
    severity: str
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class RowResult:
    values: dict
    changes: list[Change] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)


def _issue(result, column, code, message, severity="alerta", details=None):
    result.issues.append(Issue(column, code, severity, message, details or {}))


def _text(original, column, result, *, collapse=False):
    if original is None:
        return None
    if not isinstance(original, str):
        _issue(
            result,
            column,
            "TIPO_INVALIDO",
            "O campo precisa ser texto; o valor original foi preservado no bruto.",
            "erro",
        )
        return None
    value = " ".join(original.split()) if collapse else original.strip()
    return value or None


def _json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return copy.deepcopy(value)


def _change(result, column, original, treated, code):
    # An ISO string converted to DATE is an audited type conversion even if its
    # JSON representation remains the same calendar date.
    if original != treated or type(original) is not type(treated):
        result.changes.append(Change(column, _json_value(original), _json_value(treated), code))


def calculate_cnpj_digits(base):
    """Official Receita Federal/SERPRO modulo-11 algorithm for 12 ASCII positions.

    Reference: https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/
    publicacoes/documentos-tecnicos/cnpj/manual-dv-cnpj.pdf
    Character value is ord(character) - 48, including A=17 through Z=42.
    """
    if not isinstance(base, str) or not re.fullmatch(r"[A-Z0-9]{12}", base, re.ASCII):
        raise ValueError("A base do CNPJ precisa ter 12 posições ASCII A–Z/0–9.")

    def digit(text, weights):
        remainder = (
            sum((ord(char) - 48) * weight for char, weight in zip(text, weights, strict=True)) % 11
        )
        return "0" if remainder < 2 else str(11 - remainder)

    first = digit(base, _CNPJ_FIRST_WEIGHTS)
    return first + digit(base + first, _CNPJ_SECOND_WEIGHTS)


def _cnpj(original, result):
    text = _text(original, "cnpj", result)
    if text is None:
        status = (
            "estrutura_invalida"
            if original is not None and not isinstance(original, str)
            else "ausente"
        )
        if status == "ausente":
            _issue(result, "cnpj", "CNPJ_AUSENTE", "CNPJ obrigatório não informado.", "erro")
        return None, status
    value = re.sub(r"[./-]", "", text).translate(_ASCII_UPPER)
    if len(value) > 14:
        _issue(
            result,
            "cnpj",
            "CNPJ_EXCEDE_LIMITE",
            (\n                "O CNPJ informado ultrapassa 14 posições. Confira o número completo e "
                "informe novamente; nenhum caractere foi descartado."
            ),
            "erro",
            details={"tamanho_recebido": len(value)},
        )
        return None, "estrutura_invalida"
    if not _CNPJ_STRUCTURE.fullmatch(value):
        _issue(
            result,
            "cnpj",
            "CNPJ_ESTRUTURA_INVALIDA",
            (\n                "O CNPJ precisa ter 14 posições: 12 letras ou números e dois "
                "dígitos verificadores numéricos."
            ),
            "erro",
            details={"tamanho_recebido": len(value)},
        )
        return value, "estrutura_invalida"
    if value.isdigit() and len(set(value)) == 1:
        _issue(
            result,
            "cnpj",
            "CNPJ_SEQUENCIA_REPETIDA",
            "Uma sequência de dígitos repetidos não é um CNPJ utilizável.",
            "erro",
        )
        return value, "verificador_invalido"
    if value[-2:] != calculate_cnpj_digits(value[:12]):
        _issue(
            result,
            "cnpj",
            "CNPJ_VERIFICADOR_INVALIDO",
            "Dígitos verificadores incompatíveis; o número não foi corrigido.",
        )
        return value, "verificador_invalido"
    return value, "valido"


def _phone(original, result):
    text = _text(original, "telefone", result)
    if text is None:
        return None
    if not re.fullmatch(r"\+?[0-9(). \t-]+", text, re.ASCII):
        _issue(
            result,
            "telefone",
            "TELEFONE_FORMATO_INVALIDO",
            "Telefone contém caracteres não reconhecidos ou ramal não separado.",
            "erro",
        )
        return text
    digits = re.sub(r"[(). \t-]", "", text)
    if digits.startswith("+"):
        candidate, expected = digits, digits
    elif digits.startswith("00"):
        candidate = "+" + digits[2:]
        expected = candidate
    elif digits.startswith("55") and len(digits) in {12, 13}:
        candidate, expected = "+" + digits, "+" + digits
    elif len(digits) in {10, 11} and not digits.startswith("0"):
        candidate, expected = digits, "+55" + digits
    else:
        _issue(
            result,
            "telefone",
            "TELEFONE_DDD_OU_TAMANHO",
            "Informe DDD e número completo; nenhum dígito será inventado.",
            "erro",
        )
        return text
    try:
        number = phonenumbers.parse(candidate, None if candidate.startswith("+") else "BR")
    except phonenumbers.NumberParseException:
        _issue(
            result,
            "telefone",
            "TELEFONE_INVALIDO",
            "DDI, DDD ou número de telefone não reconhecido.",
            "erro",
        )
        return text
    formatted = phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
    if not phonenumbers.is_valid_number(number) or formatted != expected:
        _issue(
            result,
            "telefone",
            "TELEFONE_INVALIDO",
            "DDI, DDD ou número inválido; o telefone foi preservado sem inventar dígitos.",
            "erro",
        )
        return text
    return formatted


def _email(original, result):
    text = _text(original, "email", result)
    if text is None:
        return None
    try:
        # A syntax check only: never trigger DNS/network from this ETL step.
        return validate_email(text, check_deliverability=False).normalized
    except EmailNotValidError:
        _issue(
            result,
            "email",
            "EMAIL_SINTAXE_INVALIDA",
            "Endereço de e-mail com sintaxe ou domínio inválido.",
            "erro",
        )
        return text


def _cep(original, result):
    # Only the separators listed by CEP-001 may disappear. Generic strip()
    # would incorrectly accept newlines/non-breaking spaces around a CEP.
    text = (
        (original.strip(" \t") or None)
        if isinstance(original, str)
        else _text(original, "cep", result)
    )
    if text is None:
        status = (
            "formato_invalido"
            if original is not None and not isinstance(original, str)
            else "ausente"
        )
        if status == "ausente":
            _issue(result, "cep", "CEP_AUSENTE", "CEP não informado; não houve consulta externa.")
        return None, status
    value = re.sub(r"[ \t.-]", "", text)
    if not re.fullmatch(r"[0-9]{8}", value, re.ASCII):
        _issue(
            result,
            "cep",
            "CEP_FORMATO_INVALIDO",
            "CEP precisa de oito dígitos ASCII e separadores permitidos; não foi completado.",
            "erro",
        )
        return value, "formato_invalido"
    if value == "00000000":
        _issue(result, "cep", "CEP_ZERADO", "CEP zerado não é utilizável.", "erro")
        return value, "valor_zerado"
    return value, "formato_valido_nao_consultado"


def _uf(original, result):
    text = _text(original, "uf", result, collapse=True)
    if text is None:
        if original is None or isinstance(original, str):
            _issue(result, "uf", "UF_AUSENTE", "UF não informada.")
        return None
    acronym = text.translate(_ASCII_UPPER)
    if acronym in UF_NAMES:
        return acronym
    mapped = UF_BY_NAME.get(comparison_key(text))
    if mapped:
        return mapped
    _issue(
        result,
        "uf",
        "UF_INVALIDA",
        "UF não pertence à referência local das 27 unidades federativas.",
        "erro",
    )
    return acronym


def _city(original, result):
    text = _text(original, "cidade", result, collapse=True)
    if text is None:
        if original is None or isinstance(original, str):
            _issue(
                result,
                "cidade",
                "CIDADE_AUSENTE",
                "Cidade não informada; não foi presumido um município.",
            )
        return None
    return CITY_SPELLINGS.get(comparison_key(text), text)


def _neighborhood(original, uf, city, result):
    text = _text(original, "bairro_informado", result, collapse=True)
    if text is None:
        if original is None or isinstance(original, str):
            _issue(
                result,
                "bairro_informado",
                "BAIRRO_AUSENTE",
                "Bairro não informado; nenhum bairro foi inferido por CEP.",
            )
        return None, None
    alias = DF_NEIGHBORHOODS.get(comparison_key(text))
    if alias:
        if uf == "DF" and (city is None or comparison_key(city) == "brasilia"):
            return alias
        _issue(
            result,
            "bairro_informado",
            "BAIRRO_CONTEXTO_NAO_CONFIRMADO",
            "Equivalência do DF não aplicada sem UF/cidade compatíveis; detalhe original preservado.",
        )
    return text, text


def _registration_date(original, result):
    if isinstance(original, datetime):
        return original.date()
    if isinstance(original, date):
        return original
    text = _text(original, "data_cadastro", result)
    if text is None:
        if original is None or isinstance(original, str):
            _issue(result, "data_cadastro", "DATA_AUSENTE", "Data de cadastro não informada.")
        return None
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text, re.ASCII):
            return date.fromisoformat(text)
        match = re.fullmatch(r"([0-9]{2})([/\-])([0-9]{2})\2([0-9]{4})", text, re.ASCII)
        if match:
            # Explicit Brazilian day/month order; never infer month/day.
            return date(int(match[4]), int(match[3]), int(match[1]))
        match = re.fullmatch(r"([0-9]{1,2})[-/ ]([A-Za-zÀ-ÿ]+)\.?[-/ ]([0-9]{4})", text)
        if match and comparison_key(match[2]) in PORTUGUESE_MONTHS:
            return date(int(match[3]), PORTUGUESE_MONTHS[comparison_key(match[2])], int(match[1]))
        match = _MONTH_FIRST_DATE.fullmatch(text)
        if match and comparison_key(match[1]) in MONTH_FIRST_MONTHS:
            # A named month fixes the order; never infer US numeric dates.
            return date(int(match[3]), MONTH_FIRST_MONTHS[comparison_key(match[1])], int(match[2]))
        if re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?",
            text,
            re.ASCII,
        ):
            # Excel datetimes are serialized as this ISO representation by readers.
            return datetime.fromisoformat(text).date()
    except ValueError:
        _issue(
            result,
            "data_cadastro",
            "DATA_INVALIDA",
            "Data impossível no calendário; não houve inversão de dia e mês.",
            "erro",
        )
        return None
    if re.fullmatch(r"[0-9]{1,2}[/\-][0-9]{1,2}[/\-][0-9]{2}", text, re.ASCII):
        _issue(
            result,
            "data_cadastro",
            "DATA_AMBIGUA",
            "Ano de dois dígitos é ambíguo; informe o ano com quatro dígitos.",
            "erro",
        )
    else:
        _issue(
            result,
            "data_cadastro",
            "DATA_FORMATO_NAO_SUPORTADO",
            "Use ISO AAAA-MM-DD, DD/MM/AAAA, DD-MM-AAAA, mês português após o dia ou mês inglês/português no formato Aug 18, 2022.",
            "erro",
        )
    return None


def _row(record):
    result = RowResult(values={})
    values = result.values
    for column, missing_code, missing_message in (
        ("id_cliente", "ID_AUSENTE", "Identificador do cliente não informado."),
        ("razao_social", "RAZAO_AUSENTE", "Razão social não informada."),
        ("vendedor_responsavel", None, None),
    ):
        values[column] = _text(record.get(column), column, result, collapse=column != "id_cliente")
        if (
            values[column] is None
            and missing_code
            and (record.get(column) is None or isinstance(record.get(column), str))
        ):
            _issue(result, column, missing_code, missing_message)
    seller = values["vendedor_responsavel"]
    if seller:
        values["vendedor_responsavel"] = SELLER_EQUIVALENCES.get(comparison_key(seller), seller)
    values["cnpj"], values["status_cnpj"] = _cnpj(record.get("cnpj"), result)
    values["telefone"] = _phone(record.get("telefone"), result)
    values["email"] = _email(record.get("email"), result)
    values["cep"], values["status_cep"] = _cep(record.get("cep"), result)
    values["uf"] = _uf(record.get("uf"), result)
    values["cidade"] = _city(record.get("cidade"), result)
    values["bairro_informado"], values["bairro_agrupamento"] = _neighborhood(
        record.get("bairro_informado"),
        values["uf"],
        values["cidade"],
        result,
    )
    values["data_cadastro"] = _registration_date(record.get("data_cadastro"), result)
    codes = {
        "id_cliente": "ID_APARAR_ESPACOS",
        "razao_social": "RAZAO_ESPACOS",
        "cnpj": "CNPJ_NORMALIZAR",
        "telefone": "TELEFONE_NORMALIZAR",
        "email": "EMAIL_NORMALIZAR",
        "cep": "CEP_NORMALIZAR",
        "uf": "UF_REFERENCIA_LOCAL",
        "cidade": "CIDADE_GRAFIA_LOCAL",
        "bairro_informado": "BAIRRO_EQUIVALENCIA_LOCAL",
        "data_cadastro": "DATA_FORMATO_EXPLICITO",
        "vendedor_responsavel": "VENDEDOR_ESPACOS",
    }
    date_original = record.get("data_cadastro")
    if (
        values["data_cadastro"] is not None
        and isinstance(date_original, str)
        and _MONTH_FIRST_DATE.fullmatch(date_original.strip())
    ):
        codes["data_cadastro"] = "DATA_MES_NOME_INICIAL"
    neighborhood_text = record.get("bairro_informado")
    if not (
        isinstance(neighborhood_text, str)
        and comparison_key(neighborhood_text) in DF_NEIGHBORHOODS
        and values["uf"] == "DF"
        and (values["cidade"] is None or comparison_key(values["cidade"]) == "brasilia")
    ):
        codes["bairro_informado"] = "BAIRRO_ESPACOS"
    for column in REQUIRED_COLUMNS:
        code = (
            "TIPO_INCOMPATIVEL"
            if any(
                issue.field == column and issue.code == "TIPO_INVALIDO" for issue in result.issues
            )
            else codes[column]
        )
        _change(result, column, record.get(column), values[column], code)
    _change(result, "bairro_agrupamento", None, values["bairro_agrupamento"], "BAIRRO_AGRUPAMENTO")
    return result


def normalize_records(records):
    """Normalize an ordered batch, preserving every input and every row.

    pandas dtype=object retains text/nulls and performs batch-local duplicate
    detection. Row rules are deterministic and use only local references.
    """
    if not records:
        return []
    frame = pd.DataFrame(
        [{column: record.get(column) for column in REQUIRED_COLUMNS} for record in records],
        columns=REQUIRED_COLUMNS,
        dtype=object,
    )
    results = [_row(record) for record in frame.to_dict(orient="records")]
    for column, code, message in (
        (
            "id_cliente",
            "ID_DUPLICADO",
            "Identificador repetido dentro desta execução; nenhuma linha foi excluída.",
        ),
        (
            "email",
            "EMAIL_DUPLICADO",
            "E-mail repetido nesta execução; isso não prova duplicidade de clientes.",
        ),
    ):
        series = pd.Series([result.values[column] for result in results], dtype=object)
        # Email repetitions ignore case only for alerting, never mutate local parts.
        comparison = series.map(
            lambda value: (
                value.casefold() if column == "email" and isinstance(value, str) else value
            )
        )
        duplicates = comparison.notna() & comparison.duplicated(keep=False)
        for index in duplicates[duplicates].index:
            _issue(results[index], column, code, message)
    for result in results:
        severities = {issue.severity for issue in result.issues}
        result.values["status_qualidade"] = (
            "invalido"
            if "erro" in severities
            else "com_alertas"
            if "alerta" in severities
            else "valido"
        )
    return results
