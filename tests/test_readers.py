"""Reader contracts, preservation and malicious/malformed input boundaries."""

import csv
import json
import re
from io import BytesIO, StringIO
from zipfile import ZIP_DEFLATED, ZipFile

import openpyxl
import pytest
import xlwt
from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula

from apps.etl.services.readers import (
    REQUIRED_COLUMNS,
    ImportValidationError,
    SheetSelectionRequired,
    inspect_file,
)


@pytest.fixture
def reader_row():
    return {
        "id_cliente": "0007",
        "razao_social": "  Comércio Fictício  ",
        "cnpj": "00AB1234000155",
        "telefone": "0011999999999",
        "email": "",
        "bairro_informado": "",
        "cep": "00123456",
        "cidade": "Brasília",
        "uf": "DF",
        "data_cadastro": "31/02/2024",
        "vendedor_responsavel": "NA",
    }


def csv_bytes(columns, rows, delimiter=";", encoding="utf-8"):
    output = StringIO(newline="")
    writer = csv.writer(output, delimiter=delimiter)
    writer.writerow(columns)
    writer.writerows(rows)
    return output.getvalue().encode(encoding)


def workbook_bytes(columns, rows, extension="xlsx", multiple_sheets=False):
    output = BytesIO()
    if extension == "xlsx":
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.title = "Clientes"
        sheet.append(columns)
        for row in rows:
            sheet.append(row)
        if multiple_sheets:
            workbook.create_sheet("Outra aba")
        workbook.save(output)
        workbook.close()
    else:
        workbook = xlwt.Workbook()
        sheet = workbook.add_sheet("Clientes")
        for row_index, row in enumerate([columns, *rows]):
            for column_index, value in enumerate(row):
                if value is not None:
                    sheet.write(row_index, column_index, value)
        if multiple_sheets:
            workbook.add_sheet("Outra aba")
        workbook.save(output)
    return output.getvalue()


@pytest.mark.parametrize("extension", ["csv", "xls", "xlsx", "json"])
def test_supported_formats_preserve_identifiers_and_values(reader_row, extension):
    columns = list(REQUIRED_COLUMNS)
    values = [reader_row[column] for column in columns]
    if extension == "csv":
        content = csv_bytes(columns, [values])
    elif extension == "json":
        content = json.dumps([reader_row]).encode()
    else:
        content = workbook_bytes(columns, [values], extension)
    result = inspect_file(BytesIO(content), filename=f"clientes.{extension}")
    assert result.total_linhas == 1
    assert result.columns == columns
    for name in (
        "id_cliente",
        "cnpj",
        "telefone",
        "cep",
        "razao_social",
        "data_cadastro",
        "vendedor_responsavel",
    ):
        assert result.rows[0][name] == reader_row[name]
    assert result.rows[0]["email"] in ("", None)


def test_csv_reordered_columns_additional_fields_empty_and_blank_records(reader_row):
    columns = ["observacao", *reversed(REQUIRED_COLUMNS)]
    row = {**reader_row, "observacao": "<script>alert(1)</script>"}
    content = (
        csv_bytes(columns, [[row[column] for column in columns], [""] * len(columns)]) + b"\r\n"
    )
    result = inspect_file(BytesIO(content), filename="clientes.csv")
    assert result.columns == columns
    assert result.total_linhas == 3
    assert result.rows[0] == row
    assert all(value == "" for value in result.rows[1].values())
    assert all(value == "" for value in result.rows[2].values())


def test_csv_comma_cp1252_and_no_na_inference(reader_row):
    columns = list(REQUIRED_COLUMNS)
    content = csv_bytes(columns, [[reader_row[column] for column in columns]], ",", "cp1252")
    result = inspect_file(BytesIO(content), filename="CLIENTES.CSV", delimiter=",")
    assert result.rows[0] == reader_row


@pytest.mark.parametrize(
    "columns,message",
    [
        (list(REQUIRED_COLUMNS[:-1]), "ausentes"),
        ([*REQUIRED_COLUMNS, "cnpj"], "duplicados"),
        ([*REQUIRED_COLUMNS, ""], "não vazios"),
    ],
)
def test_csv_rejects_invalid_headers(columns, message):
    with pytest.raises(ImportValidationError, match=message):
        inspect_file(BytesIO(csv_bytes(columns, [[""] * len(columns)])), filename="dados.csv")


@pytest.mark.parametrize("row", [["too", "few"], [""] * 12])
def test_csv_rejects_rows_with_different_number_of_fields(row):
    with pytest.raises(ImportValidationError, match="quantidade de campos"):
        inspect_file(BytesIO(csv_bytes(REQUIRED_COLUMNS, [row])), filename="dados.csv")


@pytest.mark.parametrize(
    "extension,content",
    [
        ("csv", b"\x00\x01\x02"),
        ("csv", b"PK\x03\x04"),
        ("xlsx", b"not a workbook"),
        ("xls", b"not a workbook"),
        ("json", b"{broken"),
        ("exe", b"anything"),
        ("csv", b""),
        ("json", b"[]"),
        ("json", b"{}"),
        ("json", b"[null]"),
    ],
)
def test_corrupt_and_unsupported_files_fail_safely(extension, content):
    with pytest.raises(ImportValidationError):
        inspect_file(BytesIO(content), filename=f"dados.{extension}")


def test_json_preserves_nested_extras_and_fills_missing_object_values(reader_row):
    other = {"id_cliente": "0008", "observacao": {"tags": ["primeira", None], "ativo": True}}
    result = inspect_file(BytesIO(json.dumps([reader_row, other]).encode()), filename="dados.json")
    assert result.rows[0] == {**reader_row, "observacao": None}
    assert result.rows[1]["cnpj"] is None
    assert result.rows[1]["observacao"] == other["observacao"]


@pytest.mark.parametrize(
    "content", [b'[{"id_cliente":"1","id_cliente":"2"}]', b'[{"x":NaN}]', b'[{"x":Infinity}]']
)
def test_json_rejects_duplicate_keys_and_nonfinite_numbers(content):
    with pytest.raises(ImportValidationError):
        inspect_file(BytesIO(content), filename="dados.json")


@pytest.mark.parametrize("extension", ["xls", "xlsx", "json"])
def test_numeric_identifiers_require_explicit_text(reader_row, extension):
    reader_row["cnpj"] = 1234
    if extension == "json":
        content = json.dumps([reader_row]).encode()
    else:
        content = workbook_bytes(list(reader_row), [list(reader_row.values())], extension)
    with pytest.raises(ImportValidationError, match="Salve esses valores como texto"):
        inspect_file(BytesIO(content), filename=f"dados.{extension}")


@pytest.mark.parametrize("extension", ["xls", "xlsx"])
def test_multiple_sheets_require_selection_and_validate_requested_name(reader_row, extension):
    content = workbook_bytes(list(reader_row), [list(reader_row.values())], extension, True)
    with pytest.raises(SheetSelectionRequired) as caught:
        inspect_file(BytesIO(content), filename=f"dados.{extension}")
    assert caught.value.sheet_names == ["Clientes", "Outra aba"]
    result = inspect_file(BytesIO(content), filename=f"dados.{extension}", sheet_name="Clientes")
    assert result.selected_sheet == "Clientes"
    assert result.sheet_names == ["Clientes", "Outra aba"]
    with pytest.raises(ImportValidationError, match="não existe"):
        inspect_file(BytesIO(content), filename=f"dados.{extension}", sheet_name="desconhecida")


def test_xlsx_formula_is_preserved_as_literal_and_never_calculated(reader_row):
    reader_row["razao_social"] = '=HYPERLINK("https://example.invalid", "Teste")'
    content = workbook_bytes(list(reader_row), [list(reader_row.values())])
    result = inspect_file(BytesIO(content), filename="dados.xlsx")
    assert result.rows[0]["razao_social"] == reader_row["razao_social"]


def test_duplicate_excel_headers_rejected_before_pandas_can_rename(reader_row):
    columns = [*reader_row, "cnpj"]
    content = workbook_bytes(columns, [[*reader_row.values(), "extra"]])
    with pytest.raises(ImportValidationError, match="duplicados"):
        inspect_file(BytesIO(content), filename="dados.xlsx")


def test_row_column_and_cell_limits(settings, reader_row):
    columns = list(reader_row)
    content = csv_bytes(columns, [list(reader_row.values())] * 2)
    settings.ETL_MAX_ROWS = 1
    with pytest.raises(ImportValidationError, match="linhas"):
        inspect_file(BytesIO(content), filename="dados.csv")
    settings.ETL_MAX_ROWS = 10
    settings.ETL_MAX_COLUMNS = 10
    with pytest.raises(ImportValidationError, match="colunas"):
        inspect_file(BytesIO(content), filename="dados.csv")
    settings.ETL_MAX_COLUMNS = 20
    settings.ETL_MAX_CELLS = 11
    with pytest.raises(ImportValidationError, match="células"):
        inspect_file(BytesIO(content), filename="dados.csv")


def test_reader_enforces_byte_limit(settings):
    settings.ETL_MAX_UPLOAD_BYTES = 5
    with pytest.raises(ImportValidationError, match="tamanho"):
        inspect_file(BytesIO(b"123456"), filename="dados.csv")


def test_expanded_xlsx_limit(settings, reader_row):
    settings.ETL_MAX_EXPANDED_BYTES = 10
    content = workbook_bytes(list(reader_row), [list(reader_row.values())])
    with pytest.raises(ImportValidationError, match="descompactado"):
        inspect_file(BytesIO(content), filename="dados.xlsx")


def test_xlsx_renamed_zip_is_rejected():
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("hello.txt", "not a workbook")
    with pytest.raises(ImportValidationError, match="não corresponde"):
        inspect_file(BytesIO(output.getvalue()), filename="dados.xlsx")


def test_json_null_character_rejected(reader_row):
    reader_row["razao_social"] = "inválido\x00"
    with pytest.raises(ImportValidationError, match="caracteres Unicode"):
        inspect_file(BytesIO(json.dumps([reader_row]).encode()), filename="dados.json")


@pytest.mark.parametrize("replacement", ['"\\ud800"', '"\\udfff"', "1e400"])
def test_json_rejects_unpaired_surrogates_and_numeric_overflow(reader_row, replacement):
    content = json.dumps([{**reader_row, "extra": "PLACEHOLDER"}]).replace(
        '"PLACEHOLDER"', replacement
    )
    with pytest.raises(ImportValidationError):
        inspect_file(BytesIO(content.encode()), filename="dados.json")


def rewrite_workbook(content, rewrite):
    output = BytesIO()
    with ZipFile(BytesIO(content)) as source, ZipFile(output, "w", ZIP_DEFLATED) as target:
        for member in source.infolist():
            target.writestr(member.filename, rewrite(member.filename, source.read(member.filename)))
    return output.getvalue()


def test_xlsx_false_dimensions_do_not_truncate_original_data(reader_row):
    content = workbook_bytes(list(reader_row), [list(reader_row.values())] * 2)

    def shrink_dimension(name, value):
        if name == "xl/worksheets/sheet1.xml":
            return re.sub(rb'<dimension ref="[^"]+"', b'<dimension ref="A1:A1"', value)
        return value

    result = inspect_file(
        BytesIO(rewrite_workbook(content, shrink_dimension)), filename="dados.xlsx"
    )
    assert result.total_linhas == 2
    assert result.columns == list(reader_row)


def test_xlsx_malformed_xml_is_user_facing(reader_row):
    content = workbook_bytes(list(reader_row), [list(reader_row.values())])
    invalid = rewrite_workbook(
        content, lambda name, value: b"<broken" if name == "xl/workbook.xml" else value
    )
    with pytest.raises(ImportValidationError):
        inspect_file(BytesIO(invalid), filename="dados.xlsx")


@pytest.mark.parametrize(
    "change,message",
    [
        (lambda value: value.replace(b'r="A2"', b'r="ZZZ2"'), "colunas"),
        (lambda value: value.replace(b'<row r="2"', b'<row r="1048576"'), "linhas"),
        (lambda value: value.replace(b'<row r="2"', b'<row r="1"'), "repetidas"),
        (lambda value: value.replace(b'r="B2"', b'r="A2"'), "repetidas"),
    ],
)
def test_xlsx_rejects_sparse_or_duplicate_coordinates_before_expansion(reader_row, change, message):
    content = workbook_bytes(list(reader_row), [list(reader_row.values())])

    def corrupt_coordinates(name, value):
        if name == "xl/worksheets/sheet1.xml":
            value = re.sub(rb'<dimension ref="[^"]+"', b'<dimension ref="A1:A1"', value)
            return change(value)
        return value

    with pytest.raises(ImportValidationError, match=message):
        inspect_file(BytesIO(rewrite_workbook(content, corrupt_coordinates)), filename="dados.xlsx")


def test_xlsx_array_formula_preserved_as_literal(reader_row):
    expression = "=SUM(1,2)"
    reader_row["razao_social"] = ArrayFormula(ref="B2", text=expression)
    content = workbook_bytes(list(reader_row), [list(reader_row.values())])
    result = inspect_file(BytesIO(content), filename="dados.xlsx")
    assert result.rows[0]["razao_social"] == expression
    json.dumps(result.rows)


def test_xlsx_data_table_formula_without_text_is_rejected_safely(reader_row):
    reader_row["razao_social"] = DataTableFormula(ref="B2")
    content = workbook_bytes(list(reader_row), [list(reader_row.values())])
    with pytest.raises(ImportValidationError, match="fórmula de tabela"):
        inspect_file(BytesIO(content), filename="dados.xlsx")


def test_xlsx_unsupported_compression_method_is_user_facing(reader_row):
    content = bytearray(workbook_bytes(list(reader_row), [list(reader_row.values())]))
    local = content.index(b"PK\x03\x04")
    central = content.index(b"PK\x01\x02")
    content[local + 8 : local + 10] = (99).to_bytes(2, "little")
    content[central + 10 : central + 12] = (99).to_bytes(2, "little")
    with pytest.raises(ImportValidationError, match="compactação"):
        inspect_file(BytesIO(content), filename="dados.xlsx")
