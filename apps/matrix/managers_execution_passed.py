from django.db import IntegrityError, models, transaction


class MatrixExecutionPassedCaseQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def numbers_of(self, record):
        """NO. of the cases chosen in a record, in the order they were chosen."""
        return list(
            self.filter(record=record).order_by("pk").values_list("case_number", flat=True)
        )

    def assigned_to_other_records(self, matrix, record):
        """NO. already chosen in any other record of the matrix."""
        return set(
            self.of_matrix(matrix)
            .exclude(record=record)
            .values_list("case_number", flat=True)
        )

    def assign(self, record, case_number):
        """Choose a case in a record.

        Returns True if the case is in the record afterwards, False if it already belongs
        to another record (a case can only be in one record of the matrix).
        """
        try:
            with transaction.atomic():
                obj, created = self.get_or_create(
                    matrix_id=record.matrix_id,
                    case_number=case_number,
                    defaults={"record": record},
                )
        except IntegrityError:
            return False
        return created or obj.record_id == record.pk

    def unassign(self, record, case_number):
        """Take a case out of the record, so it can be chosen again."""
        return self.filter(record=record, case_number=case_number).delete()[0]


MatrixExecutionPassedCaseManager = models.Manager.from_queryset(
    MatrixExecutionPassedCaseQuerySet
)