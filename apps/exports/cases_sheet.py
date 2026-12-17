"""Cases of a matrix -> sheet "Casos en Ejecución" of the Excel template."""

from .xlsx_writer import SheetFill, fill_sheets

SHEET_NAME = "Casos en Ejecución"

# Sheet columns (A..L):
# Fase | Canal / Región | Trámite | ID - JIRA | ID CP | Nombre del CP | Descripción del CP |
# Precondiciones | Estatus | Fecha de ejecución | Insumos | Comentarios
COLUMNS = 12

SUPPLY_FIELDS = (
    ("curp", "CURP"),
    ("dn", "DN"),
    ("iccid", "ICCID"),
    ("imei", "IMEI"),
    ("sku", "SKU"),
    ("rfc", "RFC"),
    ("op", "OP"),
    ("os", "OS"),
)


def supplies_text(case) -> str:
    """One supply per block (one "LABEL: value" per line); blocks separated by a blank line."""
    blocks = []
    for supply in case.supply_items.all():
        lines = [
            f"{label}: {getattr(supply, field)}"
            for field, label in SUPPLY_FIELDS
            if getattr(supply, field)
        ]
        if lines:
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def phase_value(case) -> str:
    """The phase of the case; if it has none, the phase of its first step (when valid)."""
    from apps.matrix.models import MatrixCase

    if case.phase:
        return case.phase
    valid = set(MatrixCase.Phase.values)  # IOT, E2E, UAT (what the sheet list accepts)
    for step in case.steps.all():  # steps come ordered by position
        candidate = (step.phase or "").strip().upper()
        if candidate in valid:
            return candidate
    return ""


def case_row(case) -> list:
    return [
        phase_value(case),
        case.channel_region,
        case.scenario,            # Trámite
        case.jira_id,
        case.number,              # ID CP
        case.name,
        case.expected_result,     # Descripción del CP
        case.preconditions,
        case.get_status_display(),
        case.execution_date,      # a date, or None (left empty)
        supplies_text(case),
        case.comment,
    ]


def cases_fill(matrix) -> SheetFill:
    """The cases of the matrix, ready to be written in the sheet."""
    cases = matrix.cases.order_by("position").prefetch_related("supply_items", "steps")
    return SheetFill(SHEET_NAME, [case_row(case) for case in cases], columns=COLUMNS)


def write_cases(matrix, template_path, output_path) -> int:
    """Only the cases sheet. Returns how many cases were written."""
    return fill_sheets(template_path, output_path, [cases_fill(matrix)])[SHEET_NAME]