from django.db import models


class MatrixExecutionHistoryQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def by_date(self):
        """The latest day first; inside a day, in the order the records were created."""
        return self.order_by("-date", "pk")


def time_text(value):
    """A time as "HH:MM" (24 hours), or "" when there is none."""
    return value.strftime("%H:%M") if value else ""


class MatrixExecutionHistoryManager(models.Manager.from_queryset(MatrixExecutionHistoryQuerySet)):
    def viewer_data(self, matrix):
        """The records of the matrix as plain data for the page, in the order they are shown.
        The total is not saved: the page calculates it from the two times. "passed" is the NO.
        of the cases chosen in the record, in the order they were chosen."""
        records = self.of_matrix(matrix).by_date().prefetch_related("passed_cases")
        return [
            {
                "id": record.pk,
                "date": record.date.isoformat(),
                "start_time": time_text(record.start_time),
                "end_time": time_text(record.end_time),
                "passed": [item.case_number for item in record.passed_cases.all()],
            }
            for record in records
        ]

    def create_for(self, matrix, **values):
        """Creates a record of the matrix (the date is today unless one is given)."""
        return self.create(matrix=matrix, **values)

    def update_fields(self, record, **values):
        """Saves some fields of the record."""
        for name, value in values.items():
            setattr(record, name, value)
        record.save(update_fields=list(values))
        return record