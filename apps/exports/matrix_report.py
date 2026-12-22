"""The whole report: the execution plan (title, general status, events and defects by legacy,
last executions and channels / regions), cases, events, defects, change requests and important
notes of a matrix, each one in its sheet of the Excel template (cell by cell, so the charts of
the template keep working)."""

import re

from django.utils import timezone

from .cases_sheet import cases_fill
from .models import ExportDefectsByLegacy, ExportEventsByLegacy, ExportGeneralStatus, ExportTitles
from .xlsx_writer import SheetFill, TemplateError, fill_sheets

PLAN_SHEET = "PlanEjecución"
EVENTS_SHEET = "Bitácora Eventos"
DEFECTS_SHEET = "Defectos"
CHANGE_REQUESTS_SHEET = "Change Request"
NOTES_SHEET = "Notas importantes"

# Execution plan: the title goes in B2 (rows 2 to 4 and columns B to W are merged there).
PLAN_TITLE_CELL = (2, 1)

# Execution plan: the general status goes in C10 (rows 10 to 13 of column C are merged in the
# template, so the top cell is the one that holds the value).
STATUS_CELL = (10, 2)

# Execution plan: the two "by legacy" tables go in rows 12 to 15 (one row per legacy, in the
# order of the modal). Defects: R = Legado, S = # Defectos, T = # Días Atención.
# Events: W = Legado, X = # Eventos, Y = # Hrs:M.
LEGACY_FIRST_ROW = 12
DEFECTS_BY_LEGACY_FIRST_COLUMN = 17  # R
EVENTS_BY_LEGACY_FIRST_COLUMN = 22   # W

# Execution plan: the last executions go in rows 23 to 27, columns C to F:
# Fecha | Hora inicio | Hora fin | Total. The most recent one (today's, if any) goes first.
HISTORY_FIRST_ROW = 23
HISTORY_ROWS = 5
HISTORY_FIRST_COLUMN = 2  # C

# Execution plan: the channels / regions of the cases go in column C, rows 33 to 37 (up to 5).
GROUPS_FIRST_ROW = 33
GROUPS_COLUMN = 2  # C
MAX_GROUPS = 5

# Fase | Categoria | Descripción | ID | CP Afectado | Legado | Responsable de solución |
# Estatus | Fecha Inicio | Fecha Cierre | Tiempo de Solución | ...
EVENTS_COLUMNS = 14    # ... | Hora Inicio | Hora Fin | Tiempo Total
DEFECTS_COLUMNS = 12   # ... | PRIORIDAD
CHANGE_REQUESTS_COLUMNS = 11

# In these three sheets the data starts in row 3 (row 2 has the headers).
FIRST_ROW = 3

# Important notes: A is only a margin; B = Notas importantes, C = Siguientes pasos,
# D = Responsable. The data starts in row 7 (rows 3, 4 and 6 hold the date and the titles,
# merged across B:D in the template).
NOTES_FIRST_ROW = 7
NOTES_COLUMNS = 4
NOTES_TITLE_COLUMN = 1  # B

TOO_MANY_GROUPS_MESSAGE = "Son más de 5 canales / regiones. Ponte en contacto con el administrador."

_HOURS = re.compile(r"^(\d{1,3}):([0-5]\d)$")


class ReportBlocked(TemplateError):
    """The report cannot be made yet. The message tells the person what to do."""


def missing_channel_message(count: int) -> str:
    plural = "s" if count != 1 else ""
    return (
        f"Aún hay {count} prueba{plural} sin Canal / Región. "
        "Llena ese dato en todas las pruebas para continuar."
    )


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
    return [
        change.phase,
        change.get_category_display(),
        change.description,
        change.request_id,
        change.affected_cp,
        change.legacy,
        change.solution_owner,
        change.get_status_display(),
        change.start_date,
        change.end_date,
        change.solution_time,
    ]


def note_row(note) -> list:
    # The date of the note is not exported; column A is only a margin.
    return [None, note.important_notes, note.next_steps, note.responsible]


def hours(value) -> str:
    """A time as HH:MM (24 hours); no time as an empty text."""
    return f"{value:%H:%M}" if value else ""


def total_time(start, end) -> str:
    """End minus start as HH:MM. Empty when one of the two times is missing or the end is
    before the start."""
    if not start or not end:
        return ""
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    if minutes < 0:
        return ""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def history_row(record) -> list:
    """Fecha | Hora inicio | Hora fin | Total of one record of the execution history."""
    if record is None:  # no record: the row is left empty (it also clears the template's)
        return [None, "", "", ""]
    return [
        record.date,
        hours(record.start_time),
        hours(record.end_time),
        total_time(record.start_time, record.end_time),
    ]


def time_value(text):
    """"HH:MM" as an Excel time (a fraction of a day: "06:00" -> 0.25, "36:00" -> 1.5).

    It is a real time, not a text, so the charts and the sums of the template can use it; the
    template's own cell format decides how it looks. Anything that is not HH:MM is returned
    as it is.
    """
    match = _HOURS.match(str(text or "").strip())
    if not match:
        return text
    return (int(match.group(1)) * 60 + int(match.group(2))) / 1440


def general_status_text(matrix) -> str:
    """The general status as the person reads it (FINALIZADO, DETENIDO, EN EJECUCIÓN)."""
    value = ExportGeneralStatus.objects.viewer_data(matrix)
    try:
        return ExportGeneralStatus.Status(value).label
    except ValueError:  # a value that is not in the list anymore
        return str(value)


def legacy_cells(matrix) -> dict:
    """The "Defectos por legado" and "Eventos por legado" tables of the modal, as cells of the
    execution plan: {(row, col): value}. The 4 rows of each table are always written; a row
    that was never edited goes with its default values.

    Counts and days go as numbers, the hours of the events as an Excel time, and an empty
    legacy clears its cell.
    """
    tables = (
        (
            ExportDefectsByLegacy.objects.viewer_data(matrix),
            DEFECTS_BY_LEGACY_FIRST_COLUMN,
            ("legacy", "defects_count", "days_attended"),
        ),
        (
            ExportEventsByLegacy.objects.viewer_data(matrix),
            EVENTS_BY_LEGACY_FIRST_COLUMN,
            ("legacy", "events_count", "hours"),
        ),
    )

    cells = {}
    for rows, first_column, names in tables:
        for offset, row in enumerate(rows):
            for position, name in enumerate(names):
                value = row[name]
                if name == "days_attended":
                    value = int(value) if str(value).isdigit() else value
                elif name == "hours":
                    value = time_value(value)
                cells[(LEGACY_FIRST_ROW + offset, first_column + position)] = value
    return cells


def channel_groups(matrix) -> list:
    """The channels / regions the cases of the matrix belong to (each one once), in the order
    of the list of the application.

    Raises ReportBlocked when a case has no channel / region yet, or when there are more
    groups than the sheet has rows for.
    """
    from apps.matrix.models import MatrixCase

    cases = matrix.cases.all()
    missing = cases.filter(channel_region="").count()
    if missing:
        raise ReportBlocked(missing_channel_message(missing))

    present = set(cases.values_list("channel_region", flat=True).distinct())
    known = [value for value, _label in MatrixCase.Channel.choices if value in present]
    others = sorted(present - set(known))  # a value that is not in the list anymore
    groups = known + others
    if len(groups) > MAX_GROUPS:
        raise ReportBlocked(TOO_MANY_GROUPS_MESSAGE)
    return groups


def plan_fill(matrix, titles) -> SheetFill:
    """The execution plan sheet: the report title, the general status, the events and defects
    by legacy, the last 5 executions (today backwards) and the channels / regions of the
    cases."""
    cells = {PLAN_TITLE_CELL: titles.execution_report_title if titles else ""}
    cells[STATUS_CELL] = general_status_text(matrix)
    cells.update(legacy_cells(matrix))

    today = timezone.localdate()
    records = list(matrix.execution_history.filter(date__lte=today).order_by("-date", "-pk")[:HISTORY_ROWS])
    records += [None] * (HISTORY_ROWS - len(records))
    for offset, record in enumerate(records):
        for position, value in enumerate(history_row(record)):
            cells[(HISTORY_FIRST_ROW + offset, HISTORY_FIRST_COLUMN + position)] = value

    groups = channel_groups(matrix)
    groups += [""] * (MAX_GROUPS - len(groups))  # the rows left over are cleared
    for offset, group in enumerate(groups):
        cells[(GROUPS_FIRST_ROW + offset, GROUPS_COLUMN)] = group

    return SheetFill(PLAN_SHEET, cells=cells)


def notes_fill(matrix, titles) -> SheetFill:
    """Only the notes of TODAY, plus today's date and the titles in the merged cells above.

    The notes go in the order they were created (the first one first), like in the page."""
    today = timezone.localdate()
    notes = matrix.notes.filter(date=today).order_by("pk")
    return SheetFill(
        NOTES_SHEET,
        [note_row(note) for note in notes],
        first_row=NOTES_FIRST_ROW,
        columns=NOTES_COLUMNS,
        cells={
            (3, NOTES_TITLE_COLUMN): f"FECHA {today:%d/%m/%Y}",
            (4, NOTES_TITLE_COLUMN): titles.important_notes_title if titles else "",
            (6, NOTES_TITLE_COLUMN): titles.important_notes_subtitle if titles else "",
        },
    )


def report_fills(matrix) -> list:
    """Every sheet of the report, in the order they are written.

    Events, defects and change requests go in the order they were created (the first one
    first), whatever their date, like in the pages.

    Raises ReportBlocked (before anything is written) when the data is not ready."""
    titles = ExportTitles.objects.filter(matrix=matrix).first()
    events = matrix.events.order_by("pk")
    defects = matrix.defects.order_by("pk")
    changes = matrix.change_requests.order_by("pk")
    return [
        plan_fill(matrix, titles),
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
        notes_fill(matrix, titles),
    ]


def write_report(matrix, template_path, output_path) -> dict:
    """Copy of the template with the matrix data. Returns {sheet: rows written}."""
    return fill_sheets(template_path, output_path, report_fills(matrix))