from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from .managers import (
    DEFAULT_GENERAL_STATUS,
    ExportGeneralStatusQuerySet,
    ExportLegacyQuerySet,
    ExportTitlesQuerySet,
)

HOURS_VALIDATOR = RegexValidator(r"^\d{1,3}:[0-5]\d$", "Usa el formato HH:MM, por ejemplo 02:30.")
DAYS_VALIDATOR = RegexValidator(r"^\d{1,5}$", "Escribe solo números enteros, por ejemplo 3.")


class ExportTitles(models.Model):
    """Titles written into the Excel sheets when a matrix is exported."""

    matrix = models.OneToOneField(
        "matrix.Matrix",
        on_delete=models.PROTECT,
        related_name="export_titles",
    )
    execution_report_title = models.CharField(max_length=150, blank=True, default="")
    important_notes_title = models.CharField(max_length=150, blank=True, default="")
    important_notes_subtitle = models.CharField(max_length=150, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    objects = ExportTitlesQuerySet.as_manager()

    class Meta:
        verbose_name = "Títulos de exportación"
        verbose_name_plural = "Títulos de exportación"

    def __str__(self):
        return f"Títulos de exportación · matriz {self.matrix_id}"


class ExportGeneralStatus(models.Model):
    """The general status of the matrix, written in the execution plan of the Excel."""

    class Status(models.TextChoices):
        FINISHED = "FINISHED", "FINALIZADO"
        STOPPED = "STOPPED", "DETENIDO"
        RUNNING = "RUNNING", "EN EJECUCIÓN"

    matrix = models.OneToOneField(
        "matrix.Matrix",
        on_delete=models.PROTECT,
        related_name="export_general_status",
    )
    status = models.CharField(
        "Estatus general",
        max_length=10,
        choices=Status.choices,
        default=DEFAULT_GENERAL_STATUS,
    )
    updated_at = models.DateTimeField(auto_now=True)

    objects = ExportGeneralStatusQuerySet.as_manager()

    class Meta:
        verbose_name = "Estatus general"
        verbose_name_plural = "Estatus general"

    def __str__(self):
        return f"{self.get_status_display()} · matriz {self.matrix_id}"


class ExportLegacyRow(models.Model):
    """What the two "by legacy" tables of the modal have in common.

    Each table has 4 rows per matrix (slot 1 to 4). The row is identified by its slot, not by
    the legacy name, so the legacy can be renamed. The legacy is a short text: the modal
    offers SISACT, CRM-BES, CCS and BUS, but any other name can be written. It cannot repeat
    inside the same matrix and table (see the constraint of each model).
    """

    slot = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(4)])
    legacy = models.CharField("Legado", max_length=50, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ["slot"]


class ExportEventsByLegacy(ExportLegacyRow):
    """Events by legacy: how many events each legacy had and the hours they took (HH:MM)."""

    # the fields the modal edits, in the order of its columns
    EDITABLE_FIELDS = ("legacy", "events_count", "hours")

    matrix = models.ForeignKey(
        "matrix.Matrix",
        on_delete=models.PROTECT,
        related_name="export_events_by_legacy",
    )
    events_count = models.PositiveIntegerField("# Eventos", default=0)
    hours = models.CharField("# Hrs:M", max_length=6, default="00:00", validators=[HOURS_VALIDATOR])

    objects = ExportLegacyQuerySet.as_manager()

    class Meta(ExportLegacyRow.Meta):
        verbose_name = "Eventos por legado"
        verbose_name_plural = "Eventos por legado"
        constraints = [
            models.UniqueConstraint(
                fields=["matrix", "slot"], name="unique_events_by_legacy_slot_per_matrix"
            ),
            models.UniqueConstraint(
                Lower("legacy"),
                "matrix",
                condition=~Q(legacy=""),
                name="unique_events_by_legacy_name_per_matrix",
            ),
        ]

    def __str__(self):
        return f"{self.legacy or '—'} · {self.events_count} eventos · {self.hours}"


class ExportDefectsByLegacy(ExportLegacyRow):
    """Defects by legacy: how many defects each legacy had and the days they took."""

    EDITABLE_FIELDS = ("legacy", "defects_count", "days_attended")

    matrix = models.ForeignKey(
        "matrix.Matrix",
        on_delete=models.PROTECT,
        related_name="export_defects_by_legacy",
    )
    defects_count = models.PositiveIntegerField("# Defectos", default=0)
    days_attended = models.CharField(
        "# Días Atención", max_length=5, default="0", validators=[DAYS_VALIDATOR]
    )

    objects = ExportLegacyQuerySet.as_manager()

    class Meta(ExportLegacyRow.Meta):
        verbose_name = "Defectos por legado"
        verbose_name_plural = "Defectos por legado"
        constraints = [
            models.UniqueConstraint(
                fields=["matrix", "slot"], name="unique_defects_by_legacy_slot_per_matrix"
            ),
            models.UniqueConstraint(
                Lower("legacy"),
                "matrix",
                condition=~Q(legacy=""),
                name="unique_defects_by_legacy_name_per_matrix",
            ),
        ]

    def __str__(self):
        return f"{self.legacy or '—'} · {self.defects_count} defectos · {self.days_attended} días"