"""Reads the test-matrix Excel.

Step 1: the header dictionary (headers.json) and the search of the header row.
Step 2: reading the matrix sheet (one case per row, the ten required fields).

Headers can be in any column and any order; they are found by name, never by position.
Nothing here touches the database.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from openpyxl import load_workbook

DICTIONARY_FILE = Path(__file__).with_name("headers.json")
MAX_HEADER_SCAN_ROWS = 50  # the header row must be within these first rows
MAX_BLANK_ROWS = 100  # stop reading after this many consecutive empty rows
MAX_MERGED_CELLS = 5000  # giant merged ranges are ignored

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


def clean_value(value) -> str:
    """A cell value as clean text. Line breaks are kept (steps and preconditions use them)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, datetime):
        if value.time() == time(0, 0):
            return value.date().isoformat()
        return value.isoformat(sep=" ", timespec="minutes")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # 101.0 -> "101"
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def short(text: str, limit: int = 40) -> str:
    """A short, single-line version of a text, for warning messages."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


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


# --- reading rows -------------------------------------------------------------
def merged_values(sheet) -> dict:
    """(row, column) -> value for the cells covered by a merged range.

    Excel keeps the value only in the top-left cell of a merged range; the others come
    empty. Columns are 1-based here, like in openpyxl.
    """
    filled = {}
    for merged in sheet.merged_cells.ranges:
        size = (merged.max_row - merged.min_row + 1) * (merged.max_col - merged.min_col + 1)
        if size > MAX_MERGED_CELLS:
            continue
        value = sheet.cell(merged.min_row, merged.min_col).value
        if value is None:
            continue
        for row in range(merged.min_row, merged.max_row + 1):
            for column in range(merged.min_col, merged.max_col + 1):
                filled[(row, column)] = value
    return filled


def iter_data_rows(sheet, start_row: int):
    """Yields (excel row number, list of clean text values) for the rows with data.

    - A row is empty when its OWN cells are empty. A merged range that crosses an empty row
      does not make it a data row.
    - In a row with data, an empty cell that is part of a merged range takes the value of
      that range.
    - Reading stops after MAX_BLANK_ROWS empty rows in a row: Excel often reports thousands
      of formatted empty rows.
    """
    merged = merged_values(sheet)
    blanks = 0
    for row_number, row in enumerate(
        sheet.iter_rows(min_row=start_row, values_only=True), start=start_row
    ):
        own = [clean_value(value) for value in row]
        if not any(own):
            blanks += 1
            if blanks >= MAX_BLANK_ROWS:
                break
            continue
        blanks = 0
        values = [
            text or clean_value(merged.get((row_number, index + 1)))
            for index, text in enumerate(own)
        ]
        yield row_number, values


def pick(values: list, columns: dict, key: str) -> str:
    """The text of a field in a row ('' when the column does not exist)."""
    index = columns.get(key)
    return values[index] if index is not None and index < len(values) else ""


# --- the matrix sheet ---------------------------------------------------------
class Field(NamedTuple):
    key: str
    label: str
    value: str


@dataclass
class MatrixCase:
    row: int  # Excel row number
    fields: list  # list of Field, in the order of the dictionary

    @property
    def data(self) -> dict:
        return {item.key: item.value for item in self.fields}

    def to_dict(self) -> dict:
        return {"row": self.row, **self.data}


@dataclass
class MatrixSheet:
    sheet: str
    header_row: int
    cases: list
    warnings: list = field(default_factory=list)

    def to_dict(self) -> dict:
        """Plain data (lists, dicts and text): ready to be saved into models later."""
        return {
            "sheet": self.sheet,
            "header_row": self.header_row,
            "cases": [case.to_dict() for case in self.cases],
            "warnings": list(self.warnings),
        }


def read_matrix(sheet, headers: HeaderMap, section: Section):
    """Every row with data below the headers is a case. Returns (cases, warnings)."""
    cases, warnings = [], []
    rows_by_id = defaultdict(list)
    for row_number, values in iter_data_rows(sheet, headers.row + 1):
        fields = [
            Field(spec.key, spec.label, pick(values, headers.columns, spec.key))
            for spec in section.fields
        ]
        data = {item.key: item.value for item in fields}
        if not data["case_name"]:
            number = f" (NO. {data['id']})" if data["id"] else ""
            warnings.append(
                f"Matriz, fila {row_number}: no tiene nombre del caso de prueba{number}; "
                "se omitió."
            )
            continue
        if data["id"]:
            rows_by_id[data["id"]].append(row_number)
        else:
            warnings.append(
                f"Matriz, fila {row_number}: el caso '{short(data['case_name'])}' no tiene NO.; "
                "no se podrá enlazar con sus pasos."
            )
        cases.append(MatrixCase(row_number, fields))

    for number, rows in rows_by_id.items():
        if len(rows) > 1:
            where = ", ".join(str(row) for row in rows)
            warnings.append(f"Matriz: el NO. '{number}' está repetido (filas {where}).")
    return cases, warnings


def extract_matrix(path, sheet_name: str) -> MatrixSheet:
    """Opens the Excel and reads the chosen sheet as the test matrix. Nothing is saved."""
    section = load_dictionary()[MATRIX]
    workbook = open_workbook(path)
    try:
        sheet = get_sheet(workbook, sheet_name)
        headers = find_headers(sheet, section)
        cases, warnings = read_matrix(sheet, headers, section)
    finally:
        workbook.close()
    if not cases:
        raise ExcelImportError(
            f"La hoja '{sheet_name}' tiene encabezados pero no tiene casos de prueba debajo."
        )
    return MatrixSheet(
        sheet=sheet_name,
        header_row=headers.row,
        cases=cases,
        warnings=headers.warnings + warnings,
    )
# --- the steps sheet ----------------------------------------------------------
STEP_KEYS = ("step_id", "action", "expected_result", "comments")  # these belong to a step


def join_text(current: str, new: str) -> str:
    """Adds a text under the current one (line break). A repeated text is not added twice:
    merged cells repeat the same text in every row of their range."""
    if not new:
        return current
    if not current:
        return new
    if current == new or current.endswith("\n" + new):
        return current
    return f"{current}\n{new}"


@dataclass
class Step:
    rows: list  # Excel rows that form this step
    step_id: str
    action: str
    expected_result: str
    comments: str

    def to_dict(self) -> dict:
        return {
            "rows": list(self.rows),
            "step_id": self.step_id,
            "action": self.action,
            "expected_result": self.expected_result,
            "comments": self.comments,
        }


@dataclass
class StepsCase:
    row: int  # first Excel row of the case
    id: str
    fields: list  # case-level Field list (optional ones only when the column exists)
    steps: list

    @property
    def data(self) -> dict:
        return {item.key: item.value for item in self.fields}

    @property
    def name(self) -> str:
        return self.data.get("name", "")


def read_steps(sheet, headers: HeaderMap, section: Section):
    """Reads the steps sheet. Returns (cases, warnings).

    - A new case starts when the ID changes. The same ID, or an empty one, continues the case.
    - The case data comes from its first row.
    - Consecutive rows with the same ID-Paso (or without one) are ONE step: their texts are
      joined with line breaks.
    """
    case_specs = [
        spec for spec in section.fields
        if spec.key not in STEP_KEYS and (spec.required or spec.key in headers.columns)
    ]
    cases, warnings, orphans = [], [], []
    current = step = None

    for row_number, values in iter_data_rows(sheet, headers.row + 1):
        case_id = pick(values, headers.columns, "id")
        if case_id and (current is None or case_id != current.id):
            fields = [
                Field(spec.key, spec.label, pick(values, headers.columns, spec.key))
                for spec in case_specs
            ]
            current = StepsCase(row_number, case_id, fields, [])
            cases.append(current)
            step = None
        elif current is None:  # data before the first ID
            orphans.append(row_number)
            continue

        step_id = pick(values, headers.columns, "step_id")
        action = pick(values, headers.columns, "action")
        result = pick(values, headers.columns, "expected_result")
        comments = pick(values, headers.columns, "comments")
        if not (step_id or action or result or comments):
            continue  # a row with only case-level data

        if step is None or (step_id and step_id != step.step_id):
            step = Step([row_number], step_id, action, result, comments)
            current.steps.append(step)
        else:
            step.rows.append(row_number)
            step.action = join_text(step.action, action)
            step.expected_result = join_text(step.expected_result, result)
            step.comments = join_text(step.comments, comments)

    if orphans:
        shown = ", ".join(str(row) for row in orphans[:5]) + ("…" if len(orphans) > 5 else "")
        warnings.append(f"Pasos: las filas {shown} no tienen ID de caso y se omitieron.")
    appearances = defaultdict(list)
    for case in cases:
        appearances[case.id].append(case.row)
    for number, rows in appearances.items():
        if len(rows) > 1:
            where = ", ".join(str(row) for row in rows)
            warnings.append(f"Pasos: el ID '{number}' aparece en varios bloques (filas {where}).")
    return cases, warnings


# --- sheet detection ----------------------------------------------------------
@dataclass
class SheetsInfo:
    names: list  # visible sheets
    matrix: str | None  # suggested matrix sheet
    steps: str | None  # suggested steps sheet


def detect_sheets(path) -> SheetsInfo:
    """Visible sheets and which ones look like the matrix and the steps sheet."""
    dictionary = load_dictionary()
    workbook = open_workbook(path)
    try:
        sheets = visible_sheets(workbook)
        found = {MATRIX: None, STEPS: None}
        for sheet in sheets:
            for kind in (MATRIX, STEPS):
                if found[kind] is not None:
                    continue
                try:
                    find_headers(sheet, dictionary[kind])
                except ExcelImportError:
                    continue
                found[kind] = sheet.title
                break
        return SheetsInfo([sheet.title for sheet in sheets], found[MATRIX], found[STEPS])
    finally:
        workbook.close()


# --- linking matrix <-> steps -------------------------------------------------
OK, NO_STEPS, NO_MATRIX = "ok", "no_steps", "no_matrix"
STATUS_LABELS = {OK: "Coincide", NO_STEPS: "Sin pasos", NO_MATRIX: "Sin matriz"}


def fields_block(row: int, fields: list) -> dict:
    return {"row": row, "fields": [item._asdict() for item in fields]}


@dataclass
class LinkedCase:
    id: str
    name: str
    status: str
    matrix: MatrixCase | None
    steps: StepsCase | None

    @property
    def status_label(self) -> str:
        return STATUS_LABELS[self.status]

    @property
    def step_count(self) -> int:
        return len(self.steps.steps) if self.steps else 0

    def to_dict(self) -> dict:
        matrix = fields_block(self.matrix.row, self.matrix.fields) if self.matrix else None
        steps = None
        if self.steps:
            steps = fields_block(self.steps.row, self.steps.fields)
            steps["steps"] = [step.to_dict() for step in self.steps.steps]
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "status_label": self.status_label,
            "step_count": self.step_count,
            "matrix": matrix,
            "steps": steps,
        }


@dataclass
class ImportResult:
    matrix_sheet: str
    steps_sheet: str
    cases: list
    discrepancies: list
    warnings: list

    @property
    def summary(self) -> dict:
        return {
            "total": len(self.cases),
            "ok": sum(1 for case in self.cases if case.status == OK),
            "no_steps": sum(1 for case in self.cases if case.status == NO_STEPS),
            "no_matrix": sum(1 for case in self.cases if case.status == NO_MATRIX),
            "steps": sum(case.step_count for case in self.cases),
        }

    def to_dict(self) -> dict:
        """The JSON structure of the whole import (lists, dicts and text only)."""
        return {
            "matrix_sheet": self.matrix_sheet,
            "steps_sheet": self.steps_sheet,
            "summary": self.summary,
            "discrepancies": list(self.discrepancies),
            "warnings": list(self.warnings),
            "cases": [case.to_dict() for case in self.cases],
        }


def link_cases(matrix_cases: list, steps_cases: list):
    """Links by NO. (matrix) = ID (steps). Returns (linked cases, discrepancies).

    Repeated IDs are paired in order. Matrix order first, then the cases that only exist in
    the steps sheet.
    """
    pending = defaultdict(list)
    for case in steps_cases:
        pending[case.id].append(case)

    linked, discrepancies, used = [], [], set()
    for case in matrix_cases:
        data = case.data
        queue = pending.get(data["id"]) if data["id"] else None
        match = queue.pop(0) if queue else None
        if match:
            used.add(match.row)
        status = OK if match and match.steps else NO_STEPS
        if status == NO_STEPS:
            who = f"NO. {data['id']}" if data["id"] else f"fila {case.row}"
            reason = (
                "no tiene pasos en la hoja de pasos"
                if data["id"] else "no tiene NO. y no se puede enlazar"
            )
            discrepancies.append(f"Matriz ({who}) «{short(data['case_name'])}»: {reason}.")
        linked.append(LinkedCase(data["id"], data["case_name"], status, case, match))

    for case in steps_cases:
        if case.row in used:
            continue
        discrepancies.append(
            f"Pasos (ID {case.id}) «{short(case.name)}»: tiene pasos pero no está en la matriz."
        )
        linked.append(LinkedCase(case.id, case.name, NO_MATRIX, None, case))
    return linked, discrepancies


def extract_import(path, matrix_name: str, steps_name: str) -> ImportResult:
    """Reads both sheets of the Excel and links them. Nothing is saved."""
    if matrix_name == steps_name:
        raise ExcelImportError("Elige dos hojas distintas: una para la matriz y otra para los pasos.")
    dictionary = load_dictionary()
    workbook = open_workbook(path)
    try:
        matrix_sheet = get_sheet(workbook, matrix_name)
        matrix_headers = find_headers(matrix_sheet, dictionary[MATRIX])
        matrix_cases, matrix_warnings = read_matrix(matrix_sheet, matrix_headers, dictionary[MATRIX])

        steps_sheet = get_sheet(workbook, steps_name)
        steps_headers = find_headers(steps_sheet, dictionary[STEPS])
        steps_cases, steps_warnings = read_steps(steps_sheet, steps_headers, dictionary[STEPS])
    finally:
        workbook.close()

    if not matrix_cases:
        raise ExcelImportError(f"La hoja '{matrix_name}' no tiene casos de prueba debajo de los encabezados.")
    if not steps_cases:
        raise ExcelImportError(f"La hoja '{steps_name}' no tiene casos con pasos debajo de los encabezados.")

    linked, discrepancies = link_cases(matrix_cases, steps_cases)
    warnings = matrix_headers.warnings + matrix_warnings + steps_headers.warnings + steps_warnings
    return ImportResult(matrix_name, steps_name, linked, discrepancies, warnings)