"""Writes rows into a sheet of an .xlsx template, editing the XML inside the zip.

openpyxl is NOT used on purpose: it drops the charts of the template. Here only the
sheet's <sheetData> and a few refresh flags change; every other part of the file (charts,
drawings, pivot tables, other sheets, styles) is copied byte by byte.

No format is applied: only values are written. A cell keeps the style the template already
has in that same place (if any); dates go as text DD/MM/AAAA.
"""

import os
import re
import tempfile
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

MAX_CELL_CHARS = 32000
_ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

_SHEET_DATA = re.compile(r"<sheetData(?:\s[^>]*)?(?:/>|>(.*?)</sheetData>)", re.S)
_ROW = re.compile(r"<row\b[^>]*?(?:/>|>.*?</row>)", re.S)
_OPEN_ROW = re.compile(r"<row\b[^>]*?>", re.S)
_CELL = re.compile(r"<c\b[^>]*?(?:/>|>.*?</c>)", re.S)


class TemplateError(Exception):
    """The template does not have what is needed (sheet missing, bad file...)."""


def column_letter(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def column_index(letters: str) -> int:
    value = 0
    for char in letters:
        value = value * 26 + (ord(char) - 64)
    return value - 1


def _normalize_name(text: str) -> str:
    """Sheet names compared without accents, case or extra spaces."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def _find_sheet_part(parts: dict, sheet_name: str) -> str:
    try:
        workbook = ET.fromstring(parts["xl/workbook.xml"])
        rels = ET.fromstring(parts["xl/_rels/workbook.xml.rels"])
    except (KeyError, ET.ParseError) as error:
        raise TemplateError("The file is not a valid .xlsx workbook.") from error

    sheets = list(workbook.iter(f"{{{NS_MAIN}}}sheet"))
    chosen = next((sheet for sheet in sheets if sheet.get("name") == sheet_name), None)
    if chosen is None:
        wanted = _normalize_name(sheet_name)
        chosen = next((sheet for sheet in sheets if _normalize_name(sheet.get("name")) == wanted), None)
    if chosen is None:
        raise TemplateError(f'The template has no sheet named "{sheet_name}".')
    rel_id = chosen.get(f"{{{NS_REL}}}id")

    for rel in rels.iter(f"{{{NS_PKG_REL}}}Relationship"):
        if rel.get("Id") == rel_id:
            target = rel.get("Target", "")
            return target.lstrip("/") if target.startswith("/") else "xl/" + target
    raise TemplateError(f'Could not locate the sheet "{sheet_name}" inside the file.')


def _cell_xml(ref: str, style, value) -> str:
    style_attr = f' s="{style}"' if style is not None else ""
    if value is None or value == "":
        return f'<c r="{ref}"{style_attr}/>' if style is not None else ""
    if isinstance(value, bool):
        return f'<c r="{ref}"{style_attr} t="b"><v>{int(value)}</v></c>'
    if isinstance(value, date):
        value = f"{value:%d/%m/%Y}"  # no date format is applied: the date is written as text
    if isinstance(value, (int, float)):
        return f'<c r="{ref}"{style_attr}><v>{value}</v></c>'
    text = _ILLEGAL_XML.sub("", str(value))[:MAX_CELL_CHARS]
    return (
        f'<c r="{ref}"{style_attr} t="inlineStr">'
        f'<is><t xml:space="preserve">{escape(text)}</t></is></c>'
    )


def _template_styles(rows_xml: list, first_row: int, last_row: int, ncols: int) -> dict:
    """Style the template already has in the data area: {(row, col): s}."""
    styles = {}
    for row in rows_xml:
        number = re.search(r'\sr="(\d+)"', row)
        if not number or not first_row <= int(number.group(1)) <= last_row:
            continue
        for cell in re.finditer(r"<c\b[^>]*>", row):
            tag = cell.group(0)
            ref = re.search(r'\sr="([A-Z]+)\d+"', tag)
            style = re.search(r'\ss="(\d+)"', tag)
            if ref and style:
                col = column_index(ref.group(1))
                if col < ncols:
                    styles[(int(number.group(1)), col)] = int(style.group(1))
    return styles


def _resize_tables(parts: dict, sheet_part: str, new_ref: str) -> None:
    """If the data is an Excel table, make it cover the new rows (charts follow it)."""
    rels_name = f"{os.path.dirname(sheet_part)}/_rels/{os.path.basename(sheet_part)}.rels"
    if rels_name not in parts:
        return
    rels = ET.fromstring(parts[rels_name])
    for rel in rels.iter(f"{{{NS_PKG_REL}}}Relationship"):
        if not rel.get("Type", "").endswith("/table"):
            continue
        target = rel.get("Target", "")
        if target.startswith("/"):
            table_part = target.lstrip("/")
        else:
            table_part = os.path.normpath(os.path.join(os.path.dirname(sheet_part), target))
            table_part = table_part.replace("\\", "/")
        if table_part not in parts:
            continue
        xml = parts[table_part].decode("utf-8")
        xml = re.sub(
            r"(<table\b[^>]*?\sref=\")[^\"]*(\")", rf"\g<1>{new_ref}\g<2>", xml, count=1
        )
        xml = re.sub(
            r"(<autoFilter\b[^>]*?\sref=\")[^\"]*(\")", rf"\g<1>{new_ref}\g<2>", xml, count=1
        )
        parts[table_part] = xml.encode("utf-8")


def _force_refresh(parts: dict) -> None:
    """Ask Excel to recalculate formulas and refresh pivot tables when the file is opened."""
    workbook = parts["xl/workbook.xml"].decode("utf-8")
    calc = re.search(r"<calcPr\b[^>]*?/?>", workbook)
    if calc:
        tag = calc.group(0)
        new_tag = tag if "fullCalcOnLoad" in tag else tag.replace("<calcPr", '<calcPr fullCalcOnLoad="1"', 1)
        workbook = workbook.replace(tag, new_tag, 1)
    else:
        calc_tag = '<calcPr fullCalcOnLoad="1"/>'
        for marker in (
            "<oleSize", "<customWorkbookViews", "<pivotCaches", "<smartTagPr",
            "<smartTagTypes", "<webPublishing", "<fileRecoveryPr", "<webPublishObjects",
            "<extLst", "</workbook>",
        ):
            position = workbook.find(marker)
            if position != -1:
                workbook = workbook[:position] + calc_tag + workbook[position:]
                break
    parts["xl/workbook.xml"] = workbook.encode("utf-8")

    for name in list(parts):
        if re.match(r"xl/pivotCache/pivotCacheDefinition\d*\.xml$", name):
            xml = parts[name].decode("utf-8")
            if "refreshOnLoad" not in xml:
                xml = xml.replace("<pivotCacheDefinition", '<pivotCacheDefinition refreshOnLoad="1"', 1)
                parts[name] = xml.encode("utf-8")


def _drop_calc_chain(parts: dict) -> None:
    """Removes Excel's calculation chain (the index of the cells that have formulas).

    The export writes values over cells that had formulas in the template, so the chain would
    point to formulas that no longer exist and Excel would "repair" the file. Excel builds the
    chain again by itself when it opens the file.
    """
    parts.pop("xl/calcChain.xml", None)
    for name, pattern in (
        ("[Content_Types].xml", r"<Override\b[^>]*calcChain[^>]*/>"),
        ("xl/_rels/workbook.xml.rels", r"<Relationship\b[^>]*calcChain[^>]*/>"),
    ):
        if name in parts:
            parts[name] = re.sub(pattern, "", parts[name].decode("utf-8")).encode("utf-8")


def _apply_cells(rows: list, cells: dict, first_row: int) -> list:
    """Writes single cells in the rows ABOVE the data (titles, dates...): {(row, col): value}.

    The cell keeps the style (and the merge) the template already has; only its value changes.
    """
    wanted = {}
    for (row, col), value in cells.items():
        if row < first_row:
            wanted.setdefault(row, {})[col] = value
    if not wanted:
        return rows

    by_number = {}
    for xml in rows:
        number = re.search(r'\sr="(\d+)"', xml)
        if number:
            by_number[int(number.group(1))] = xml

    for number, values in wanted.items():
        xml = by_number.get(number)
        existing = {}
        attrs = f' r="{number}"'
        if xml is not None:
            tag = _OPEN_ROW.match(xml).group(0)
            attrs = re.sub(r'\sspans="[^"]*"', "", tag[4:-2] if tag.endswith("/>") else tag[4:-1])
            if not tag.endswith("/>"):
                inner = xml[len(tag): xml.rindex("</row>")]
                for cell in _CELL.findall(inner):
                    ref = re.search(r'\sr="([A-Z]+)\d+"', cell)
                    if ref:
                        existing[column_index(ref.group(1))] = cell
        for col, value in values.items():
            old = existing.get(col, "")
            style = re.search(r'\ss="(\d+)"', old[: old.find(">") + 1]) if old else None
            new = _cell_xml(f"{column_letter(col)}{number}", int(style.group(1)) if style else None, value)
            if new:
                existing[col] = new
            else:
                existing.pop(col, None)
        by_number[number] = f"<row{attrs}>" + "".join(existing[col] for col in sorted(existing)) + "</row>"

    return [by_number[number] for number in sorted(by_number)]


@dataclass
class SheetFill:
    """What to write in one sheet: rows from `first_row` down (the rows above are kept).

    rows: list of lists; each value can be None, str, int, float, bool or datetime.date.
    Columns are 0-based (0 = A). `columns` is how many columns the sheet has (used for the
    range of the sheet and of its table, also when there are no rows). The headers are in
    the row just above `first_row`.

    cells: single cells ABOVE the data, {(row, col): value} with row 1-based and col 0-based
    (B3 is (3, 1)). Used for titles and dates; the merges of the template are kept. A fill
    with only `cells` (no rows and no columns) changes just those cells of the sheet.
    """

    name: str
    rows: list = field(default_factory=list)
    first_row: int = 2
    columns: int = 0
    cells: dict = field(default_factory=dict)


def _fill_one(parts: dict, fill: SheetFill) -> int:
    sheet_part = _find_sheet_part(parts, fill.name)
    sheet_xml = parts[sheet_part].decode("utf-8")

    data = _SHEET_DATA.search(sheet_xml)
    if not data:
        raise TemplateError(f'The sheet "{fill.name}" has no data section.')
    old_rows = _ROW.findall(data.group(1) or "")

    if not fill.rows and not fill.columns:
        # only single cells (titles): nothing else of the sheet is touched, tables included
        rows = _apply_cells(old_rows, fill.cells, 10**7)
        parts[sheet_part] = (
            sheet_xml[: data.start()] + "<sheetData>" + "".join(rows) + "</sheetData>" + sheet_xml[data.end():]
        ).encode("utf-8")
        return 0

    ncols = max(max((len(row) for row in fill.rows), default=0), fill.columns, 1)
    data_last = fill.first_row + len(fill.rows) - 1  # < first_row when there are no rows

    before, after, last_old = [], [], 0
    for row in old_rows:
        number = re.search(r'\sr="(\d+)"', row)
        if not number:
            continue
        n = int(number.group(1))
        last_old = max(last_old, n)
        if n < fill.first_row:
            before.append(row)
        elif n > data_last:
            after.append(row)  # the template's own rows below the data stay untouched

    before = _apply_cells(before, fill.cells, fill.first_row)
    styles = _template_styles(old_rows, fill.first_row, data_last, ncols)

    new_rows = []
    for number in range(fill.first_row, data_last + 1):
        values = fill.rows[number - fill.first_row]
        cells = "".join(
            _cell_xml(
                f"{column_letter(col)}{number}",
                styles.get((number, col)),
                values[col] if col < len(values) else None,
            )
            for col in range(ncols)
        )
        if cells:
            new_rows.append(f'<row r="{number}">{cells}</row>')

    new_data = "<sheetData>" + "".join(before) + "".join(new_rows) + "".join(after) + "</sheetData>"
    sheet_xml = sheet_xml[: data.start()] + new_data + sheet_xml[data.end():]

    dimension = f"A1:{column_letter(ncols - 1)}{max(data_last, last_old, 1)}"
    sheet_xml = re.sub(
        r'<dimension\s+ref="[^"]*"\s*/>', f'<dimension ref="{dimension}"/>', sheet_xml, count=1
    )

    parts[sheet_part] = sheet_xml.encode("utf-8")
    header_row = max(fill.first_row - 1, 1)  # the table starts at the headers, just above the data
    _resize_tables(
        parts, sheet_part, f"A{header_row}:{column_letter(ncols - 1)}{max(data_last, fill.first_row)}"
    )
    return len(fill.rows)


def fill_sheets(template_path, output_path, fills) -> dict:
    """Copy the template to output_path with every SheetFill written in its sheet.

    The template is only read. Returns {sheet name: rows written}.
    """
    template_path = Path(template_path)
    output_path = Path(output_path)
    if not template_path.is_file():
        raise TemplateError(f"Template not found: {template_path}")

    try:
        with zipfile.ZipFile(template_path) as source:
            order = source.namelist()
            parts = {name: source.read(name) for name in order}
    except zipfile.BadZipFile as error:
        raise TemplateError("The template is not a valid .xlsx file.") from error

    written = {fill.name: _fill_one(parts, fill) for fill in fills}
    _force_refresh(parts)
    _drop_calc_chain(parts)
    order = [name for name in order if name in parts]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(suffix=".xlsx", dir=output_path.parent)
    os.close(handle)
    try:
        with zipfile.ZipFile(temp_name, "w", zipfile.ZIP_DEFLATED) as target:
            for name in order:
                target.writestr(name, parts[name])
        os.replace(temp_name, output_path)
    finally:
        if os.path.exists(temp_name):
            os.remove(temp_name)
    return written


def fill_sheet(template_path, output_path, sheet_name: str, rows, *, first_row: int = 2) -> int:
    """One sheet only (see fill_sheets). Returns the number of rows written."""
    fill = SheetFill(sheet_name, list(rows), first_row=first_row)
    return fill_sheets(template_path, output_path, [fill])[sheet_name]