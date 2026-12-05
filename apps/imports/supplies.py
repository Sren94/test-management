"""Reads the supplies (insumos) of an Excel file.

The sheet can have merged cells and the columns in any order. Each column is found by its
header, using the variants of supplies_headers.json. The header can be spread over up to
three rows (for example a group title on top and DN, ICCID... below). Each data row says
which test case(s) it belongs to with an ID: "1", or a list like "1,2,3".
"""
import json
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .excel import ExcelImportError

HEADERS_PATH = Path(__file__).with_name("supplies_headers.json")
SUPPLY_KEYS = ("curp", "dn", "iccid", "imei", "sku", "rfc", "op", "os")
# These headers can repeat in the sheet (for example once per group of columns): all of their
# columns are read and the first value that is not empty or "NA" is used.
MULTI_KEYS = ("op", "os")
NA_VALUES = {"na", "n a"}
LABELS = {
    "id": "ID",
    "curp": "CURP",
    "dn": "DN",
    "iccid": "ICCID",
    "imei": "IMEI",
    "sku": "SKU",
    "rfc": "RFC",
    "op": "OP",
    "os": "OS",
}
HEADER_SCAN_ROWS = 30  # the header is looked for in the first rows only
HEADER_MAX_ROWS = 3  # how many consecutive rows a header can use


def normalize(text) -> str:
    """Lowercase, no accents, and any run of symbols/spaces becomes one space.
    "ID_Matriz_UAT" and "id matriz uat" give the same result."""
    text = unicodedata.normalize("NFKD", str(text if text is not None else ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


@lru_cache(maxsize=1)
def header_lookup() -> dict:
    """normalized variant -> key (id, curp, dn, ...)."""
    data = json.loads(HEADERS_PATH.read_text(encoding="utf-8"))
    lookup = {}
    for key, variants in data.items():
        for variant in variants:
            lookup[normalize(variant)] = key
    return lookup


def cell_text(value) -> str:
    """The text of a cell. Numbers without ".0", Excel's "_x000D_" marks as line breaks."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = re.sub(r"_x000[dD]_", "\r", str(value))
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def is_na(text) -> bool:
    """True for "NA" / "N/A" (the sheet writes it when there is no value)."""
    return normalize(text) in NA_VALUES


def normalize_id(text) -> str:
    """"1", "1.0" and " 1 " are the same ID. Also used to match IDs with the cases."""
    text = str(text).strip()
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".")[0]
    return text


def split_ids(text) -> list:
    """"1" -> ["1"]; "1,2,3" or "1;2;3" or one per line -> ["1", "2", "3"]. Without repeats."""
    if not text:
        return []
    parts = re.split(r"[,;|\n]+", text)
    if len(parts) == 1 and re.fullmatch(r"\d+(\s+\d+)+", parts[0].strip()):
        parts = parts[0].split()  # "1 2 3"
    ids = []
    for part in parts:
        value = normalize_id(part)
        if value and value not in ids:
            ids.append(value)
    return ids


def find_header(rows):
    """(index of the last header row, {key: column}, {key: header text}, {key: [columns]}) or None.

    The header uses 1 to 3 consecutive rows of the first rows. It needs the ID column and
    at least one supply column. When a header appears twice (for example two IMEI columns)
    the leftmost one is the column of the key; the last dict has every column of each key
    (used for the headers in MULTI_KEYS). With the same result, the shortest header wins.
    """
    lookup = header_lookup()
    limit = min(len(rows), HEADER_SCAN_ROWS)
    best = None
    for size in range(1, HEADER_MAX_ROWS + 1):
        for start in range(limit - size + 1):
            found = {}
            for row in rows[start:start + size]:
                for column, value in enumerate(row):
                    key = lookup.get(normalize(value)) if value is not None else None
                    if key:
                        found.setdefault(key, []).append((column, cell_text(value)))
            columns, labels, every = {}, {}, {}
            for key, candidates in found.items():
                candidates.sort(key=lambda item: item[0])
                columns[key], labels[key] = candidates[0]
                every[key] = sorted({column for column, _ in candidates})
            if "id" in columns and len(columns) > 1 and (best is None or len(columns) > len(best[1])):
                best = (start + size - 1, columns, labels, every)
    return best


def read_grid(sheet, max_row=None) -> list:
    """The rows of the sheet (all, or the first max_row). Every cell of a merged range gets
    the value of the top-left cell, so merges (vertical or horizontal) never leave holes."""
    grid = [list(row) for row in sheet.iter_rows(max_row=max_row, values_only=True)]
    for merged in sheet.merged_cells.ranges:
        top, left = merged.min_row - 1, merged.min_col - 1
        if top >= len(grid) or left >= len(grid[top]):
            continue
        value = grid[top][left]
        for row in range(top, min(merged.max_row, len(grid))):
            for column in range(left, min(merged.max_col, len(grid[row]))):
                grid[row][column] = value
    return grid


def is_header_row(id_text, values) -> bool:
    """True when every filled cell of the row is the header of its own column. It happens
    in the rows below a header made of merged cells, which repeat the header text."""
    lookup = header_lookup()
    filled = {key: text for key, text in {"id": id_text, **values}.items() if text}
    return bool(filled) and all(lookup.get(normalize(text)) == key for key, text in filled.items())


def open_workbook(path):
    try:
        return load_workbook(path, data_only=True)  # not read_only: merged cells are needed
    except (InvalidFileException, OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise ExcelImportError("No se pudo leer el archivo. Verifica que sea un .xlsx válido.") from error


@dataclass
class SupplySheets:
    names: list
    supplies: str = None  # the sheet that looks like the supplies one


def detect_supply_sheets(path) -> SupplySheets:
    """Sheet names, and the one with the best match of supply headers (None if no one)."""
    workbook = open_workbook(path)
    try:
        best_name, best_score = None, 0
        for sheet in workbook.worksheets:
            found = find_header(read_grid(sheet, HEADER_SCAN_ROWS))
            if found and len(found[1]) > best_score:
                best_name, best_score = sheet.title, len(found[1])
        return SupplySheets(names=list(workbook.sheetnames), supplies=best_name)
    finally:
        workbook.close()


@dataclass
class SupplyRow:
    row: int  # row number in the Excel
    ids: list
    values: dict  # curp, dn, iccid, imei, sku, rfc, op, os (only the columns the sheet has)

    def to_dict(self) -> dict:
        return {"row": self.row, "ids": self.ids, "values": self.values}


@dataclass
class SuppliesResult:
    sheet: str
    header_row: int  # the last row of the header
    columns: dict  # key -> header text as it is in the Excel
    rows: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def missing(self) -> list:
        """Supply columns the sheet does not have (information, not an error)."""
        return [key for key in SUPPLY_KEYS if key not in self.columns]

    @property
    def summary(self) -> dict:
        return {"rows": len(self.rows), "ids": len({i for row in self.rows for i in row.ids})}

    def to_dict(self) -> dict:
        return {
            "sheet": self.sheet,
            "header_row": self.header_row,
            "columns": self.columns,
            "missing": self.missing,
            "summary": self.summary,
            "warnings": self.warnings,
            "rows": [row.to_dict() for row in self.rows],
        }


def extract_supplies(path, sheet_name) -> SuppliesResult:
    """Reads the supplies of one sheet. Raises ExcelImportError if the sheet cannot be read."""
    if not sheet_name:
        raise ExcelImportError("Elige la hoja de insumos.")
    workbook = open_workbook(path)
    try:
        if sheet_name not in workbook.sheetnames:
            raise ExcelImportError(f"La hoja «{sheet_name}» no existe en el archivo.")
        grid = read_grid(workbook[sheet_name])
    finally:
        workbook.close()

    found = find_header(grid)
    if not found:
        raise ExcelImportError(
            f"No se encontraron los encabezados en la hoja «{sheet_name}». Se necesita una columna "
            "de ID (por ejemplo ID_Matriz_UAT) y al menos una de: CURP, DN, ICCID, IMEI, SKU, RFC, OP, OS."
        )
    header_index, columns, labels, every = found
    result = SuppliesResult(sheet=sheet_name, header_row=header_index + 1, columns=labels)

    def value_at(row, column):
        return cell_text(row[column]) if column < len(row) else ""

    def first_value(row, key):
        """First value that is not empty or "NA" among all the columns of the key. If they
        are all "NA", it is "NA"; if they are all empty, it is empty."""
        values = [value_at(row, column) for column in every[key]]
        for value in values:
            if value and not is_na(value):
                return value
        return next((value for value in values if value), "")

    id_column = columns["id"]
    supply_columns = {key: column for key, column in columns.items() if key != "id"}

    for index in range(header_index + 1, len(grid)):
        row = grid[index]
        id_text = value_at(row, id_column)
        values = {
            key: first_value(row, key) if key in MULTI_KEYS else value_at(row, column)
            for key, column in supply_columns.items()
        }
        if not any(value and not is_na(value) for value in values.values()):
            continue  # nothing to import in this row
        if is_header_row(id_text, values):
            continue  # a leftover row of a merged header
        ids = split_ids(id_text)
        if not ids:
            result.warnings.append(f"Fila {index + 1}: tiene insumos pero no tiene ID. Se omitió.")
            continue
        result.rows.append(SupplyRow(row=index + 1, ids=ids, values=values))

    if not result.rows:
        result.warnings.append("No se encontraron filas con ID e insumos en la hoja.")
    return result