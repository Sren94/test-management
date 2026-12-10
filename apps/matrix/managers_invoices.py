from django.db import models


class MatrixInvoiceQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def by_date(self):
        """The latest test day first; inside a day, in the order the invoices were created."""
        return self.order_by("-test_date", "pk")


class MatrixInvoiceManager(models.Manager.from_queryset(MatrixInvoiceQuerySet)):
    def viewer_data(self, matrix):
        """The invoices of the matrix as plain data for the page, in the order they are shown."""
        return [
            {
                "id": invoice.pk,
                "test_id": invoice.test_id,
                "line_data": invoice.line_data,
                "account": invoice.account,
                "region": invoice.region,
                "cycle": invoice.cycle,
                "cutoff_date": invoice.cutoff_date.isoformat() if invoice.cutoff_date else "",
                "test_date": invoice.test_date.isoformat(),
                "requested": invoice.requested,
                "comments": invoice.comments,
            }
            for invoice in self.of_matrix(matrix).by_date()
        ]

    def create_for(self, matrix, **values):
        """Creates an invoice of the matrix (the test date is today unless one is given)."""
        return self.create(matrix=matrix, **values)

    def update_fields(self, invoice, **values):
        """Saves some fields of the invoice."""
        for name, value in values.items():
            setattr(invoice, name, value)
        invoice.save(update_fields=list(values))
        return invoice