from django.db import models

# Editable title fields, in the order they appear in the modal
TITLE_FIELDS = (
    "execution_report_title",
    "important_notes_title",
    "important_notes_subtitle",
)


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