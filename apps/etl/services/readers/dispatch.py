"""Read supported file containers without trusting extensions alone."""

import csv
import json
import re
import struct
import zlib
from io import BytesIO, StringIO
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

import openpyxl
import xlrd
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import iterparse
from openpyxl.utils.cell import column_index_from_string
from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula
from xlrd.compdoc import CompDocError

from .base import (
    ImportValidationError,
    SheetSelectionRequired,
    build_result,
    ensure_room,
    limit,
    validate_columns,
    validate_text,
)


def inspect_file(file_obj, *, filename, delimiter=";", sheet_name=None):
    extension = Path(filename).suffix.lower()
    if extension not in {".csv", ".json", ".xls", ".xlsx"}:
        raise ImportValidationError("Formato não permitido. Utilize CSV, XLS, XLSX ou JSON.")
    file_obj.seek(0)
    content = file_obj.read(limit("ETL_MAX_UPLOAD_BYTES", 10 * 1024 * 1024) + 1)
    file_obj.seek(0)
    if not content:
        raise ImportValidationError("O arquivo está vazio.")
    if len(content) > limit("ETL_MAX_UPLOAD_BYTES", 10 * 1024 * 1024):
        raise ImportValidationError("O arquivo excede o limite de tamanho permitido.")
    try:
        if extension == ".csv":
            return _csv(content, delimiter)
        if extension == ".json":
            return _json(content)
        if extension == ".xlsx":
            return _xlsx(content, sheet_name)
        return _xls(content, sheet_name)
    except ImportValidationError:
        raise
    except (
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        csv.Error,
        BadZipFile,
        xlrd.XLRDError,
        OSError,
        EOFError,
        RecursionError,
        ParseError,
        DefusedXmlException,
        struct.error,
        CompDocError,
        zlib.error,
        StopIteration,
        RuntimeError,
    ) as exc:
        raise ImportValidationError(
            "Não foi possível ler o arquivo. Verifique o conteúdo e o formato informado."
        ) from exc


def _csv(content, delimiter):
    if delimiter not in {";", ","}:
        raise ImportValidationError(
            "Selecione um delimitador CSV válido: ponto e vírgula ou vírgula."
        )
    # Binary containers renamed to CSV are not text files.
    if b"\x00" in content or content.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
        raise ImportValidationError("O conteúdo não corresponde a um arquivo CSV de texto.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252")
    reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter, strict=True)
    columns = next(reader, [])
    validate_columns(columns)
    rows = []
    for row in reader:
        # A physical blank line is retained as an entirely empty record.
        rows.append(row if row else [""] * len(columns))
        ensure_room(len(rows), len(columns))
    return build_result(columns, rows)


def _object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ImportValidationError("O JSON contém chaves duplicadas em um objeto.")
        result[validate_text(key)] = value
    return result


def _nonfinite(_):
    raise ImportValidationError("O JSON contém um número não finito não permitido.")


def _json(content):
    data = json.loads(
        content.decode("utf-8-sig"),
        object_pairs_hook=_object_pairs,
        parse_constant=_nonfinite,
    )
    if not isinstance(data, list) or not data:
        raise ImportValidationError("O JSON deve conter um array não vazio de objetos.")
    if any(not isinstance(row, dict) for row in data):
        raise ImportValidationError("Cada registro do array JSON deve ser um objeto.")
    columns = list(dict.fromkeys(key for row in data for key in row))
    validate_columns(columns)
    ensure_room(len(data), len(columns))
    rows = [[row.get(column) for column in columns] for row in data]
    return build_result(columns, rows, require_text_identifiers=True)


def _select_sheet(sheet_names, sheet_name):
    if not sheet_names:
        raise ImportValidationError("A planilha não contém abas legíveis.")
    if sheet_name is None or sheet_name == "":
        if len(sheet_names) > 1:
            raise SheetSelectionRequired(sheet_names)
        return sheet_names[0]
    if sheet_name not in sheet_names:
        raise ImportValidationError("A aba selecionada não existe nessa planilha.")
    return sheet_name


def _check_xlsx_archive(content):
    if not content.startswith(b"PK"):
        raise ImportValidationError("O conteúdo não corresponde a uma planilha XLSX.")
    with ZipFile(BytesIO(content)) as archive:
        members = archive.infolist()
        if len(members) > 10_000:
            raise ImportValidationError(
                "A estrutura interna da planilha excede o limite permitido."
            )
        if sum(member.file_size for member in members) > limit(
            "ETL_MAX_EXPANDED_BYTES", 50 * 1024 * 1024
        ):
            raise ImportValidationError(
                "A planilha excede o limite de tamanho descompactado permitido."
            )
        names = {member.filename for member in members}
        if len(names) != len(members):
            raise ImportValidationError("A planilha contém entradas internas duplicadas.")
        if any(member.compress_type not in {ZIP_STORED, ZIP_DEFLATED} for member in members):
            raise ImportValidationError(
                "A planilha utiliza um método de compactação não suportado."
            )
        if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
            raise ImportValidationError("O conteúdo não corresponde a uma planilha XLSX.")
        if any("vbaproject" in name.lower() for name in names):
            raise ImportValidationError("Planilhas com macros não são permitidas.")
        if any(member.flag_bits & 1 for member in members):
            raise ImportValidationError("Planilhas protegidas por senha não são permitidas.")
        for name in names:
            if name.endswith(".xml"):
                _check_worksheet_xml(archive, name)


def _check_worksheet_xml(archive, name):
    """Bound actual coordinates before openpyxl can expand sparse XML rows.

    Every XML entry is considered, including nonstandard worksheet paths from
    workbook relationships. Reject repeated/out-of-order coordinates because
    spreadsheet readers may otherwise silently discard those cells or rows.
    """
    with archive.open(name) as source:
        iterator = iterparse(source, events=("start", "end"))
        _, root = next(iterator)
        if root.tag.rsplit("}", 1)[-1] != "worksheet":
            return
        previous_row = 0
        current_row = None
        previous_column = 0
        maximum_column = 0
        for event, element in iterator:
            tag = element.tag.rsplit("}", 1)[-1]
            if event == "start" and tag == "row":
                row_index = int(element.attrib.get("r", previous_row + 1))
                if current_row is not None or row_index <= previous_row:
                    raise ImportValidationError(
                        "A planilha contém linhas repetidas ou fora de ordem."
                    )
                ensure_room(max(row_index - 1, 0), maximum_column)
                current_row = row_index
                previous_row = row_index
                previous_column = 0
            elif event == "start" and tag == "c":
                if current_row is None:
                    raise ImportValidationError(
                        "A planilha contém células fora de uma linha válida."
                    )
                coordinate = element.attrib.get("r")
                if coordinate:
                    match = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", coordinate)
                    if not match or int(match[2]) != current_row:
                        raise ImportValidationError(
                            "A planilha contém uma coordenada de célula inválida."
                        )
                    column_index = column_index_from_string(match[1])
                else:
                    column_index = previous_column + 1
                if column_index <= previous_column:
                    raise ImportValidationError(
                        "A planilha contém células repetidas ou fora de ordem."
                    )
                if column_index > limit("ETL_MAX_COLUMNS", 200):
                    raise ImportValidationError("O arquivo excede o limite de colunas permitido.")
                maximum_column = max(maximum_column, column_index)
                ensure_room(max(current_row - 1, 0), maximum_column)
                previous_column = column_index
            elif event == "end":
                if tag == "row":
                    current_row = None
                element.clear()


def _xlsx_value(value):
    if isinstance(value, ArrayFormula) and isinstance(value.text, str):
        return value.text
    if isinstance(value, (ArrayFormula, DataTableFormula)):
        raise ImportValidationError(
            "A planilha contém uma fórmula de tabela sem representação textual. Salve a célula como texto."
        )
    return value


def _xlsx(content, sheet_name):
    _check_xlsx_archive(content)
    workbook = openpyxl.load_workbook(
        BytesIO(content),
        read_only=True,
        data_only=False,
        keep_links=False,
    )
    try:
        names = workbook.sheetnames
        selected = _select_sheet(names, sheet_name)
        sheet = workbook[selected]
        # Check dimensions before iterating, including deliberately inflated XML.
        column_count = sheet.max_column or 0
        row_count = max((sheet.max_row or 1) - 1, 0)
        if column_count > limit("ETL_MAX_COLUMNS", 200):
            raise ImportValidationError("O arquivo excede o limite de colunas permitido.")
        ensure_room(row_count, column_count)
        # Read actual cells as well: an untrusted worksheet can claim a smaller
        # dimension than its data. This prevents silent truncation of records.
        sheet.reset_dimensions()
        iterator = sheet.iter_rows(values_only=True)
        columns = list(next(iterator, ()))
        validate_columns(columns)
        rows = []
        for row in iterator:
            values = [_xlsx_value(value) for value in row]
            if len(values) > len(columns):
                raise ImportValidationError(
                    "Há linhas com quantidade de campos diferente dos cabeçalhos."
                )
            if len(values) < len(columns):
                values.extend([None] * (len(columns) - len(values)))
            rows.append(values)
            ensure_room(len(rows), len(columns))
        return build_result(
            columns,
            rows,
            require_text_identifiers=True,
            sheet_names=names,
            selected_sheet=selected,
        )
    finally:
        workbook.close()


def _xls(content, sheet_name):
    if not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise ImportValidationError("O conteúdo não corresponde a uma planilha XLS.")
    workbook = xlrd.open_workbook(file_contents=content, on_demand=True)
    try:
        names = workbook.sheet_names()
        selected = _select_sheet(names, sheet_name)
        sheet = workbook.sheet_by_name(selected)
        if sheet.ncols > limit("ETL_MAX_COLUMNS", 200):
            raise ImportValidationError("O arquivo excede o limite de colunas permitido.")
        ensure_room(max(sheet.nrows - 1, 0), sheet.ncols)
        columns = sheet.row_values(0) if sheet.nrows else []
        validate_columns(columns)
        rows = []
        for index in range(1, sheet.nrows):
            row = []
            for cell in sheet.row(index):
                if cell.ctype == xlrd.XL_CELL_DATE:
                    value = xlrd.xldate.xldate_as_datetime(cell.value, workbook.datemode)
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    raise ImportValidationError("A planilha contém uma célula com erro de leitura.")
                elif cell.ctype in {xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK}:
                    value = None
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    value = bool(cell.value)
                else:
                    value = cell.value
                row.append(value)
            rows.append(row)
        return build_result(
            columns,
            rows,
            require_text_identifiers=True,
            sheet_names=names,
            selected_sheet=selected,
        )
    finally:
        workbook.release_resources()
