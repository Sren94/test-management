"""Cases of a matrix -> sheet "Casos en Ejecución" of the Excel template."""

from apps.matrix.models import MatrixCase

from .xlsx_writer import fill_sheet

SHEET_NAME = "Casos en Ejecución"

# Sheet columns (A..L):
# Fase | Canal / Región | Trámite | ID - JIRA | ID CP | Nombre del CP | Descripción del CP |
# Precondiciones | Estatus | Fecha de ejecución | Insumos | Comentarios
DATE_COLUMN = 9      # J
SUPPLIES_COLUMN = 10  # K (multi-line text)

VALID_PHASES = set(MatrixCase.Phase.values)  # IOT, E2E, UAT (what the sheet list accepts)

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
    if case.phase:
        return case.phase
    for step in case.steps.all():  # steps come ordered by position
        candidate = (step.phase or "").strip().upper()
        if candidate in VALID_PHASES:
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


def write_cases(matrix, template_path, output_path) -> int:
    """Write the cases of the matrix into a copy of the template. Returns how many."""
    cases = matrix.cases.order_by("position").prefetch_related("supply_items", "steps")
    rows = [case_row(case) for case in cases]
    return fill_sheet(
        template_path,
        output_path,
        SHEET_NAME,
        rows,
        first_row=2,
        date_columns=(DATE_COLUMN,),
        wrap_columns=(SUPPLIES_COLUMN,),
    )