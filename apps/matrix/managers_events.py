from django.db import models


class MatrixEventQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def by_date(self):
        """The latest start day first; inside a day, in the order the events were created."""
        return self.order_by("-start_date", "pk")


class MatrixEventManager(models.Manager.from_queryset(MatrixEventQuerySet)):
    def viewer_data(self, matrix):
        """The events of the matrix as plain data for the page, in the order they are shown."""
        return [
            {
                "id": event.pk,
                "phase": event.phase,
                "category": event.category,
                "description": event.description,
                "event_id": event.event_id,
                "affected_cp": event.affected_cp,
                "legacy": event.legacy,
                "solution_owner": event.solution_owner,
                "status": event.status,
                "start_date": event.start_date.isoformat(),
                "end_date": event.end_date.isoformat() if event.end_date else "",
                "solution_time": event.solution_time,
                "start_time": event.start_time,
                "end_time": event.end_time,
                "total_time": event.total_time,
            }
            for event in self.of_matrix(matrix).by_date()
        ]

    def create_for(self, matrix, **values):
        """Creates an event of the matrix (the start date is today unless one is given)."""
        return self.create(matrix=matrix, **values)

    def update_fields(self, event, **values):
        """Saves some fields of the event."""
        for name, value in values.items():
            setattr(event, name, value)
        event.save(update_fields=list(values))
        return event