from django.db import models


class MatrixNoteQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def by_date(self):
        """The latest day first; inside a day, in the order the notes were created."""
        return self.order_by("-date", "pk")


class MatrixNoteManager(models.Manager.from_queryset(MatrixNoteQuerySet)):
    def viewer_data(self, matrix):
        """The notes of the matrix as plain data for the page, in the order they are shown."""
        return [
            {
                "id": note.pk,
                "date": note.date.isoformat(),
                "important_notes": note.important_notes,
                "next_steps": note.next_steps,
                "responsible": note.responsible,
            }
            for note in self.of_matrix(matrix).by_date()
        ]

    def create_for(self, matrix, **values):
        """Creates a note of the matrix (the date is today unless one is given)."""
        return self.create(matrix=matrix, **values)

    def update_fields(self, note, **values):
        """Saves some fields of the note."""
        for name, value in values.items():
            setattr(note, name, value)
        note.save(update_fields=list(values))
        return note