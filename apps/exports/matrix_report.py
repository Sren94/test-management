"""The whole report: cases, events, defects and change requests of a matrix, each one in its
sheet of the Excel template (cell by cell, so the charts of the template keep working)."""

from .cases_sheet import cases_fill
from .xlsx_writer import SheetFill, fill_sheets

EVENTS_SHEET = "Bitácora Eventos"
DEFECTS_SHEET = "Defectos"
CHANGE_REQUESTS_SHEET = "Change Request"

# Fase | Categoria | Descripción | ID | CP Afectado | Legado | Responsable de solución |
# Estatus | Fecha Inicio | Fecha Cierre | Tiempo de Solución | ...
EVENTS_COLUMNS = 14    # ... | Hora Inicio | Hora Fin | Tiempo Total
DEFECTS_COLUMNS = 12   # ... | PRIORIDAD
CHANGE_REQUESTS_COLUMNS = 11

# In these three sheets the data starts in row 3 (row 2 has the headers).
FIRST_ROW = 3


def event_row(event) -> list:
    return [
        event.phase,
        event.get_category_display(),
        event.description,
        event.event_id,
        event.affected_cp,
        event.legacy,
        event.solution_owner,
        event.get_status_display(),
        event.start_date,
        event.end_date,
        event.solution_time,
        event.start_time,
        event.end_time,
        event.total_time,
    ]


def defect_row(defect) -> list:
    return [
        defect.phase,
        defect.get_category_display(),
        defect.description,
        defect.defect_id,
        defect.affected_cp,
        defect.legacy,
        defect.solution_owner,
        defect.get_status_display(),
        defect.start_date,
        defect.end_date,
        defect.solution_time,
        defect.get_priority_display(),
    ]


def change_request_row(change) -> list:
    # The change request has no "Legado" nor "Estatus" yet: those two columns stay empty.
    return [
        change.phase,
        change.get_category_display(),
        change.description,
        change.request_id,
        change.affected_cp,
        "",
        change.solution_owner,
        "",
        change.start_date,
        change.end_date,
        change.solution_time,
    ]


def report_fills(matrix) -> list:
    """Every sheet of the report, in the order they are written."""
    events = matrix.events.order_by("-start_date", "pk")
    defects = matrix.defects.order_by("-start_date", "pk")
    changes = matrix.change_requests.order_by("-start_date", "pk")
    return [
        cases_fill(matrix),
        SheetFill(
            EVENTS_SHEET,
            [event_row(item) for item in events],
            columns=EVENTS_COLUMNS,
            first_row=FIRST_ROW,
        ),
        SheetFill(
            DEFECTS_SHEET,
            [defect_row(item) for item in defects],
            columns=DEFECTS_COLUMNS,
            first_row=FIRST_ROW,
        ),
        SheetFill(
            CHANGE_REQUESTS_SHEET,
            [change_request_row(item) for item in changes],
            columns=CHANGE_REQUESTS_COLUMNS,
            first_row=FIRST_ROW,
        ),
    ]


def write_report(matrix, template_path, output_path) -> dict:
    """Copy of the template with the matrix data. Returns {sheet: rows written}."""
    return fill_sheets(template_path, output_path, report_fills(matrix))