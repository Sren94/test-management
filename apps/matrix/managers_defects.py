from django.db import models


class MatrixDefectQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def in_creation_order(self):
        """The defects in the order they were created (the first one first), whatever their date."""
        return self.order_by("pk")


class MatrixDefectManager(models.Manager.from_queryset(MatrixDefectQuerySet)):
    def viewer_data(self, matrix):
        """The defects of the matrix as plain data for the page, in the order they are shown."""
        return [
            {
                "id": defect.pk,
                "phase": defect.phase,
                "category": defect.category,
                "description": defect.description,
                "defect_id": defect.defect_id,
                "affected_cp": defect.affected_cp,
                "legacy": defect.legacy,
                "solution_owner": defect.solution_owner,
                "status": defect.status,
                "start_date": defect.start_date.isoformat(),
                "end_date": defect.end_date.isoformat() if defect.end_date else "",
                "solution_time": defect.solution_time,
                "priority": defect.priority,
            }
            for defect in self.of_matrix(matrix).in_creation_order()
        ]

    def create_for(self, matrix, **values):
        """Creates a defect of the matrix (the start date is today unless one is given)."""
        return self.create(matrix=matrix, **values)

    def update_fields(self, defect, **values):
        """Saves some fields of the defect."""
        for name, value in values.items():
            setattr(defect, name, value)
        defect.save(update_fields=list(values))
        return defect