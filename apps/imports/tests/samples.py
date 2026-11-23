"""Builds small Excel files in memory-like temp paths, shaped like the real ones."""

from openpyxl import Workbook

MATRIX_HEADERS = [
    "NO.", "Vertical/Dominio", "Escenario", "Complejidad", "Nombre del caso de Prueba",
    "Tipo de Caso de Prueba", "Resultado Esperado", "Precondiciones", "Comentario", "Región",
    "Ajuste Solicitado por:",  # extra column: must be ignored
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


def make_workbook(path, sheets, hidden=()):
    """sheets: {title: [row, row, ...]}, each row a list (None = empty cell)."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, rows in sheets.items():
        sheet = workbook.create_sheet(title)
        for row in rows:
            sheet.append(row)
        if title in hidden:
            sheet.sheet_state = "hidden"
    workbook.save(path)
    return path