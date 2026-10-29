"""Shared contracts and bounded, loss-conscious tabular construction."""

import math
from dataclasses import dataclass, field
from datetime import date, datetime, time

import pandas as pd
from django.conf import settings

REQUIRED_COLUMNS = (
    "id_cliente",
    "razao_social",
    "cnpj",
    "telefone",
    "email",
    "bairro_informado",
    "cep",
    "cidade",
    "uf",
    "data_cadastro",
    "vendedor_responsavel",
)
IDENTIFIER_COLUMNS = frozenset({"id_cliente", "cnpj", "telefone", "cep"})


class ImportValidationError(ValueError):
    """A safe, user-facing structural validation failure."""


class SheetSelectionRequired(ImportValidationError):
    def __init__(self, sheet_names):
        self.sheet_names = sheet_names
        super().__init__("A planilha possui várias abas. Selecione a aba que deseja importar.")


@dataclass
class ReadResult:
    columns: list[str]
    rows: list[dict]
    sheet_names: list[str] = field(default_factory=list)
    selected_sheet: str | None = None

    @property
    def total_linhas(self):
        return len(self.rows)


def limit(name, default):
    return getattr(settings, name, default) if settings.configured else default


def validate_text(value):
    if "\x00" in value or any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ImportValidationError(
            "O arquivo contém caracteres Unicode inválidos ou nulos não suportados."
        )
    return value


def validate_columns(columns):
    if not columns:
        raise ImportValidationError("O arquivo não contém cabeçalhos.")
    if len(columns) > limit("ETL_MAX_COLUMNS", 200):
        raise ImportValidationError("O arquivo excede o limite de colunas permitido.")
    if any(not isinstance(column, str) or not column for column in columns):
        raise ImportValidationError("Todos os cabeçalhos devem ser textos não vazios.")
    for column in columns:
        validate_text(column)
    seen = set()
    duplicate = []
    for column in columns:
        if column in seen and column not in duplicate:
            duplicate.append(column)
        seen.add(column)
    if duplicate:
        raise ImportValidationError("Cabeçalhos duplicados: " + ", ".join(duplicate) + ".")
    missing = [column for column in REQUIRED_COLUMNS if column not in seen]
    if missing:
        raise ImportValidationError("Colunas obrigatórias ausentes: " + ", ".join(missing) + ".")


def ensure_room(row_count, column_count):
    if row_count > limit("ETL_MAX_ROWS", 50_000):
        raise ImportValidationError("O arquivo excede o limite de linhas permitido.")
    if row_count * column_count > limit("ETL_MAX_CELLS", 2_000_000):
        raise ImportValidationError("O arquivo excede o limite total de células permitido.")


def json_value(value):
    """Serialize workbook scalars; never trim, normalize or infer identifiers."""
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, str):
        return validate_text(value)
    if isinstance(value, float) and not math.isfinite(value):
        raise ImportValidationError("O arquivo contém um número não finito não suportado.")
    if isinstance(value, dict):
        return {validate_text(key): json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_value(item) for item in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    raise ImportValidationError(
        "A planilha contém um tipo de célula não suportado. Salve o valor como texto."
    )


def build_result(columns, rows, *, require_text_identifiers=False, **kwargs):
    validate_columns(columns)
    ensure_room(len(rows), len(columns))
    if not rows:
        raise ImportValidationError("O arquivo contém cabeçalhos, mas não possui registros.")
    serialized = []
    for row in rows:
        if len(row) != len(columns):
            raise ImportValidationError(
                "Há linhas com quantidade de campos diferente dos cabeçalhos."
            )
        mapped = {}
        for column, value in zip(columns, row, strict=True):
            if require_text_identifiers and column in IDENTIFIER_COLUMNS:
                if value is not None and not isinstance(value, str):
                    raise ImportValidationError(
                        f"A coluna {column} contém identificadores numéricos. "
                        "Salve esses valores como texto para preservar zeros à esquerda."
                    )
            mapped[column] = json_value(value)
        serialized.append(mapped)
    # dtype=object prevents pandas from inferring dates/numbers or replacing
    # identifiers. No cleaning or enrichment is performed at this stage.
    frame = pd.DataFrame(serialized, columns=columns, dtype=object)
    return ReadResult(columns=columns, rows=frame.to_dict(orient="records"), **kwargs)
