"""Reads the test-matrix Excel.

Step 1: the header dictionary (headers.json) and the search of the header row. Headers can
be in any column and any order; they are found by name, never by position.

Nothing here touches the database.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from openpyxl import load_workbook

DICTIONARY_FILE = Path(__file__).with_name("headers.json")
MAX_HEADER_SCAN_ROWS = 50  # the header row must be within these first rows

MATRIX = "matrix"
STEPS = "steps"


class ExcelImportError(Exception):
    """A problem the user can fix (bad file, wrong sheet, missing headers)."""


# --- text ---------------------------------------------------------------------
def normalize(value) -> str:
    """Comparable form of a header.

    Lowercase, no accents, collapsed spaces, no spaces around '/' and '-', and no final
    dot or colon: 'NO.' -> 'no', 'ID - Paso ' -> 'id-paso', 'Región' -> 'region'.
    """
    if value is None:
        return ""
    text = unicodedata.normalize("NFD", str(value))
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    text = re.sub(r"\s+", " ", text).strip().lower()
    text = re.sub(r"\s*([/-])\s*", r"\1", text)
    return text.rstrip(" .:")


# --- dictionary ---------------------------------------------------------------
class FieldSpec(NamedTuple):
    key: str
    label: str
    required: bool


@dataclass(frozen=True)
class Section:
    name: str
    title: str
    fields: tuple
    variants: dict  # normalized header text -> field key

    @property
    def required(self) -> list:
        return [spec for spec in self.fields if spec.required]


@lru_cache(maxsize=1)
def load_dictionary() -> dict:
    """Reads headers.json. A text that belongs to two fields is a configuration error."""
    raw = json.loads(DICTIONARY_FILE.read_text(encoding="utf-8"))
    sections = {}
    for name, definition in raw.items():
        if name.startswith("_"):  # '_help' and other notes
            continue
        fields, variants = [], {}
        for key, spec in definition["fields"].items():
            fields.append(FieldSpec(key, spec["label"], spec.get("required", False)))
            for text in [spec["label"], *spec.get("variants", [])]:
                owner = variants.setdefault(normalize(text), key)
                if owner != key:
                    raise ValueError(
                        f"headers.json ({name}): '{text}' belongs to '{owner}' and to '{key}'."
                    )
        sections[name] = Section(name, definition["title"], tuple(fields), variants)
    return sections


# --- workbook -----------------------------------------------------------------
def open_workbook(path):
    try:
        return load_workbook(path, data_only=True)  # data_only: formulas give their value
    except Exception as error:  # not an xlsx, corrupt, password protected...
        raise ExcelImportError(
            "No se pudo leer el archivo. Verifica que sea un .xlsx válido y que no esté "
            "protegido con contraseña."
        ) from error


def visible_sheets(workbook) -> list:
    """Hidden sheets (catalogs, layouts) are never offered."""
    return [sheet for sheet in workbook.worksheets if sheet.sheet_state == "visible"]


def get_sheet(workbook, name: str):
    for sheet in visible_sheets(workbook):
        if sheet.title == name:
            return sheet
    raise ExcelImportError(f"No existe la hoja visible '{name}' en el archivo.")


# --- headers ------------------------------------------------------------------
@dataclass
class HeaderMap:
    row: int  # Excel row number (1-based) where the headers are
    columns: dict  # field key -> column index (0-based)
    optional_found: list  # keys of the optional fields that exist in this sheet
    warnings: list


def find_headers(sheet, section: Section) -> HeaderMap:
    """Finds the header row and maps every known header to its column.

    The row is the first one (within the first rows) that contains ALL the required headers,
    in any order. Columns that are not in the dictionary are ignored.
    """
    best = None  # (headers found, row number, missing required fields)
    for row_number, row in enumerate(
        sheet.iter_rows(max_row=MAX_HEADER_SCAN_ROWS, values_only=True), start=1
    ):
        columns, warnings = {}, []
        for index, value in enumerate(row):
            key = section.variants.get(normalize(value))
            if key is None:
                continue
            if key in columns:
                warnings.append(
                    f"Hoja '{sheet.title}', fila {row_number}: el encabezado "
                    f"'{str(value).strip()}' está repetido; se usa la primera columna."
                )
                continue
            columns[key] = index
        missing = [spec for spec in section.required if spec.key not in columns]
        if not missing:
            required_keys = {spec.key for spec in section.required}
            optional = [spec.key for spec in section.fields if spec.key in columns
                        and spec.key not in required_keys]
            return HeaderMap(row_number, columns, optional, warnings)
        if columns and (best is None or len(columns) > best[0]):
            best = (len(columns), row_number, missing)

    if best:
        names = ", ".join(spec.label for spec in best[2])
        raise ExcelImportError(
            f"En la hoja '{sheet.title}' (elegida como {section.title}) faltan estos "
            f"encabezados obligatorios: {names}. La fila más parecida es la {best[1]}."
        )
    raise ExcelImportError(
        f"En la hoja '{sheet.title}' (elegida como {section.title}) no se encontró "
        "ninguna fila de encabezados."
    )