import re

from django.db import models

# Editable title fields, in the order they appear in the modal
TITLE_FIELDS = (
    "execution_report_title",
    "important_notes_title",
    "important_notes_subtitle",
)

# The general status of a matrix: what it shows until a person chooses another one.
DEFAULT_GENERAL_STATUS = "RUNNING"

# The two "by legacy" tables have 4 rows per matrix. A row is identified by its slot (1 to 4);
# until a row is edited it is not saved, and it shows the default legacy of its slot.
LEGACY_SLOTS = (1, 2, 3, 4)
DEFAULT_LEGACIES = {1: "SISACT", 2: "CRM-BES", 3: "CCS", 4: "BUS"}

_HOURS = re.compile(r"^(\d{1,3}):([0-5]\d)$")
_DIGITS = re.compile(r"^\d{1,5}$")


def normalize_legacy_value(field, value, default=""):
    """Cleans what was typed in a "by legacy" row before it is validated.

    The legacy loses its extra spaces. For the other fields: nothing typed becomes `default`,
    hours go as HH:MM ("2:30" -> "02:30") and whole numbers lose their leading zeros
    ("007" -> "7"). Anything else is left as it is, so the validation can refuse it.
    """
    text = " ".join((value or "").split())
    if field == "legacy":
        return text
    if not text:
        return default
    match = _HOURS.match(text)
    if match:
        return f"{int(match.group(1)):02d}:{match.group(2)}"
    if _DIGITS.match(text):
        return str(int(text))
    return text


class ExportTitlesQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def viewer_data(self, matrix):
        """Values for the modal; empty strings when nothing is saved yet."""
        row = self.of_matrix(matrix).first()
        return {field: (getattr(row, field) if row else "") for field in TITLE_FIELDS}

    def update_field(self, matrix, field, value):
        """Autosave of a single field; the row is created on the first save."""
        if field not in TITLE_FIELDS:
            raise ValueError(f"Field not editable: {field}")
        obj, _ = self.update_or_create(matrix=matrix, defaults={field: value})
        return obj


class ExportGeneralStatusQuerySet(models.QuerySet):
    """The general status of a matrix (one row per matrix, created on the first save)."""

    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def viewer_data(self, matrix):
        """The saved status, or the default one when nothing is saved yet."""
        row = self.of_matrix(matrix).first()
        return row.status if row else DEFAULT_GENERAL_STATUS

    def update_status(self, matrix, value):
        obj, _ = self.update_or_create(matrix=matrix, defaults={"status": value})
        return obj


class ExportLegacyQuerySet(models.QuerySet):
    """Shared by "Eventos por legado" and "Defectos por legado" (the model tells its fields)."""

    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def viewer_data(self, matrix):
        """The 4 rows of the matrix for the modal: the saved ones, and the default values of
        the slots that were never edited."""
        saved = {row.slot: row for row in self.of_matrix(matrix)}
        rows = []
        for slot in LEGACY_SLOTS:
            row = saved.get(slot)
            item = {"slot": slot}
            for name in self.model.EDITABLE_FIELDS:
                if row is not None:
                    item[name] = getattr(row, name)
                elif name == "legacy":
                    item[name] = DEFAULT_LEGACIES[slot]
                else:
                    item[name] = self.model._meta.get_field(name).get_default()
            rows.append(item)
        return rows

    def legacy_taken(self, matrix, slot, legacy):
        """True when ANOTHER row of the matrix already has this legacy (any capitals). It also
        counts the rows that were never saved, which show their default legacy."""
        wanted = (legacy or "").strip().lower()
        if not wanted:
            return False
        return any(
            row["slot"] != slot and (row["legacy"] or "").strip().lower() == wanted
            for row in self.viewer_data(matrix)
        )

    def update_field(self, matrix, slot, field, value):
        """Autosave of ONE field of a row. The row is created on the first save, with the
        default legacy of its slot."""
        if field not in self.model.EDITABLE_FIELDS:
            raise ValueError(f"Field not editable: {field}")
        row, _ = self.get_or_create(
            matrix=matrix, slot=slot, defaults={"legacy": DEFAULT_LEGACIES[slot]}
        )
        setattr(row, field, value)
        row.save(update_fields=[field, "updated_at"])
        return row