"""Builds small Excel files, shaped like the real ones."""

from openpyxl import Workbook

MATRIX_HEADERS = [
    "NO.", "Vertical/Dominio", "Escenario", "Complejidad", "Nombre del caso de Prueba",
    "Tipo de Caso de Prueba", "Resultado Esperado", "Precondiciones", "Comentario", "Región",
    "Ajuste Solicitado por:",  # extra column: must be ignored
]

# Keys of a matrix row, in the same order as MATRIX_HEADERS ('adjustment' is the extra column).
MATRIX_KEYS = [
    "id", "block", "scenario", "complexity", "case_name", "case_type", "expected_result",
    "preconditions", "comment", "region", "adjustment",
]

# The 38 columns of the steps sheet, as they come in the real file (note the trailing spaces).
STEPS_HEADERS = [
    "ID", "ISD", "Interfaz", "FD", "BPD", "CRD / Addendum", "Módulo ", "Grupo", "BP ",
    "Gerencia BP ", "Legado ", "Gerente legado ", "Topic", "Folio proyecto ", "Folio SISAP",
    "Versión", "Fase", "Ciclo ", "Tipo de ejecución", "Fecha de planeación de ejecución",
    "Origen de Test Cases", "Diseñado por ", "Prioridad", "Complejidad", "Periodo", "Nombre",
    "Summary", "Precondiciones", "Datos de entrada", "ID-Paso", "Pasos", "Resultado esperado",
    "Comentarios", "Area Telcel", "Label", "Tipo de oferta verticales",
    "Tipo requerimiento verticales", "Vertical(es)",
]

STEPS_REQUIRED = [
    "ID", "Nombre", "Summary", "Precondiciones", "Datos de entrada", "ID-Paso", "Pasos",
    "Resultado esperado", "Comentarios",
]


def matrix_row(**values):
    """A row of the matrix sheet in the real column order. What is not given stays empty."""
    return [values.get(key) for key in MATRIX_KEYS]


def make_workbook(path, sheets, hidden=(), merges=None):
    """sheets: {title: [row, row, ...]}, each row a list (None = empty cell).

    merges: {title: ["B4:B6", ...]} ranges to merge after writing the values.
    """
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, rows in sheets.items():
        sheet = workbook.create_sheet(title)
        for row in rows:
            sheet.append(row)
        if title in hidden:
            sheet.sheet_state = "hidden"
    for title, ranges in (merges or {}).items():
        for cell_range in ranges:
            workbook[title].merge_cells(cell_range)
    workbook.save(path)
    return path