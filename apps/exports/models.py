from django.db import models

from .managers import ExportTitlesQuerySet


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