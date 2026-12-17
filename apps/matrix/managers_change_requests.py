from django.db import models


class MatrixChangeRequestQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def by_date(self):
        """The latest start day first; inside a day, in the order the requests were created."""
        return self.order_by("-start_date", "pk")


class MatrixChangeRequestManager(models.Manager.from_queryset(MatrixChangeRequestQuerySet)):
    def viewer_data(self, matrix):
        """The change requests of the matrix as plain data for the page, in the order they are shown."""
        return [
            {
                "id": change.pk,
                "phase": change.phase,
                "category": change.category,
                "description": change.description,
                "request_id": change.request_id,
                "affected_cp": change.affected_cp,
                "legacy": change.legacy,
                "solution_owner": change.solution_owner,
                "status": change.status,
                "start_date": change.start_date.isoformat(),
                "end_date": change.end_date.isoformat() if change.end_date else "",
                "solution_time": change.solution_time,
            }
            for change in self.of_matrix(matrix).by_date()
        ]

    def create_for(self, matrix, **values):
        """Creates a change request of the matrix (the start date is today unless one is given)."""
        return self.create(matrix=matrix, **values)

    def update_fields(self, change, **values):
        """Saves some fields of the change request."""
        for name, value in values.items():
            setattr(change, name, value)
        change.save(update_fields=list(values))
        return change