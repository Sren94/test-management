"""Writes rows into a sheet of an .xlsx template, editing the XML inside the zip.

openpyxl is NOT used on purpose: it drops the charts of the template. Here only the
sheet's <sheetData>, the styles and a few refresh flags change; every other part of the
file (charts, drawings, pivot tables, other sheets) is copied byte by byte.
"""

import os
import re
import tempfile
import zipfile
import xml.etree.ElementTree as ET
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
_CELLXFS = re.compile(r"(<cellXfs\b[^>]*>)(.*?)(</cellXfs>)", re.S)
_XF = re.compile(r"<xf\b[^>]*?/>|<xf\b[^>]*?>.*?</xf>", re.S)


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


def excel_date(value: date) -> int:
    """Excel serial number of a day (1900 system)."""
    return (value - date(1899, 12, 30)).days


def _set_attr(attrs: str, name: str, value: str) -> str:
    pattern = re.compile(rf'\b{name}="[^"]*"')
    if pattern.search(attrs):
        return pattern.sub(f'{name}="{value}"', attrs)
    return f'{attrs.rstrip()} {name}="{value}"'


def _derive_style(styles: str, base: int, *, date_format=False, wrap=False):
    """Copy the xf number "base" of the styles with a date format and/or wrapped text.

    Returns (new styles xml, index of the new xf). The look of the template cell (font,
    fill, borders) is kept.
    """
    match = _CELLXFS.search(styles)
    if not match:
        raise TemplateError("The template has no cell styles (cellXfs).")
    head, body, tail = match.groups()
    xfs = _XF.findall(body)
    if not xfs:
        raise TemplateError("The template has no cell styles (cellXfs).")
    xf = xfs[base] if base < len(xfs) else xfs[0]

    parts = re.match(r"<xf\b([^>]*?)(/?)>(.*?)(?:</xf>)?$", xf, re.S)
    attrs, _, inner = parts.groups()

    if date_format:
        attrs = _set_attr(attrs, "numFmtId", "14")  # short date, shown DD/MM/AAAA in es-MX
        attrs = _set_attr(attrs, "applyNumberFormat", "1")
    if wrap:
        attrs = _set_attr(attrs, "applyAlignment", "1")
        alignment = re.search(r"<alignment\b([^>]*?)/>", inner)
        if alignment:
            new_alignment = "<alignment" + _set_attr(alignment.group(1), "wrapText", "1") + "/>"
            inner = inner.replace(alignment.group(0), new_alignment)
        else:
            inner = '<alignment vertical="top" wrapText="1"/>' + inner

    new_xf = f"<xf{attrs}>{inner}</xf>"
    new_index = len(xfs)
    head = re.sub(r'count="\d+"', f'count="{new_index + 1}"', head)
    new_styles = styles[: match.start()] + head + body + new_xf + tail + styles[match.end():]
    return new_styles, new_index


def _find_sheet_part(parts: dict, sheet_name: str) -> str:
    try:
        workbook = ET.fromstring(parts["xl/workbook.xml"])
        rels = ET.fromstring(parts["xl/_rels/workbook.xml.rels"])
    except (KeyError, ET.ParseError) as error:
        raise TemplateError("The file is not a valid .xlsx workbook.") from error

    rel_id = None
    for sheet in workbook.iter(f"{{{NS_MAIN}}}sheet"):
        if sheet.get("name") == sheet_name:
            rel_id = sheet.get(f"{{{NS_REL}}}id")
            break
    if rel_id is None:
        raise TemplateError(f'The template has no sheet named "{sheet_name}".')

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
        return f'<c r="{ref}"{style_attr}><v>{excel_date(value)}</v></c>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}"{style_attr}><v>{value}</v></c>'
    text = _ILLEGAL_XML.sub("", str(value))[:MAX_CELL_CHARS]
    return (
        f'<c r="{ref}"{style_attr} t="inlineStr">'
        f'<is><t xml:space="preserve">{escape(text)}</t></is></c>'
    )


def _template_styles(rows_xml: list, first_row: int) -> dict:
    """Style index of each column in the first data row of the template (if it has one)."""
    styles = {}
    for row in rows_xml:
        number = re.search(r'\sr="(\d+)"', row)
        if number and int(number.group(1)) == first_row:
            for cell in re.finditer(r"<c\b[^>]*>", row):
                tag = cell.group(0)
                ref = re.search(r'\sr="([A-Z]+)\d+"', tag)
                style = re.search(r'\ss="(\d+)"', tag)
                if ref and style:
                    styles[column_index(ref.group(1))] = int(style.group(1))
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


def fill_sheet(
    template_path,
    output_path,
    sheet_name: str,
    rows,
    *,
    first_row: int = 2,
    date_columns=(),
    wrap_columns=(),
) -> int:
    """Copy the template to output_path with `rows` written from `first_row` down.

    rows: list of lists (one list per row). Each value can be None, str, int, float, bool or
    datetime.date. Columns are 0-based (0 = A). Rows above `first_row` (the headers) are kept.
    The old content from `first_row` down is replaced. Returns the number of rows written.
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

    sheet_part = _find_sheet_part(parts, sheet_name)
    sheet_xml = parts[sheet_part].decode("utf-8")

    data = _SHEET_DATA.search(sheet_xml)
    if not data:
        raise TemplateError(f'The sheet "{sheet_name}" has no data section.')
    old_rows = _ROW.findall(data.group(1) or "")

    kept = []
    for row in old_rows:
        number = re.search(r'\sr="(\d+)"', row)
        if number and int(number.group(1)) < first_row:
            kept.append(row)

    column_styles = _template_styles(old_rows, first_row)
    styles_xml = parts["xl/styles.xml"].decode("utf-8")
    ncols = max((len(row) for row in rows), default=0)
    ncols = max(ncols, max(column_styles, default=-1) + 1, 1)

    # one style per column, derived from the template cell when it needs a date / wrapping
    final_styles = {}
    for col in range(ncols):
        base = column_styles.get(col)
        wants_date = col in date_columns
        wants_wrap = col in wrap_columns
        if wants_date or wants_wrap:
            styles_xml, final_styles[col] = _derive_style(
                styles_xml, base or 0, date_format=wants_date, wrap=wants_wrap
            )
        else:
            final_styles[col] = base

    new_rows = []
    for offset, values in enumerate(rows):
        number = first_row + offset
        cells = "".join(
            _cell_xml(f"{column_letter(col)}{number}", final_styles.get(col), value)
            for col, value in enumerate(values)
        )
        new_rows.append(f'<row r="{number}">{cells}</row>')

    last_row = max(first_row + len(rows) - 1, first_row)
    new_data = "<sheetData>" + "".join(kept) + "".join(new_rows) + "</sheetData>"
    sheet_xml = sheet_xml[: data.start()] + new_data + sheet_xml[data.end():]

    last_col = column_letter(ncols - 1)
    dimension = f"A1:{last_col}{last_row}"
    sheet_xml = re.sub(
        r'<dimension\s+ref="[^"]*"\s*/>', f'<dimension ref="{dimension}"/>', sheet_xml, count=1
    )

    parts[sheet_part] = sheet_xml.encode("utf-8")
    parts["xl/styles.xml"] = styles_xml.encode("utf-8")
    _resize_tables(parts, sheet_part, dimension)
    _force_refresh(parts)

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

    return len(rows)