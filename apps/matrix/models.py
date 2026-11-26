from django.db import models

# Create your models here.
from django.db import models
from django.db.models.functions import Lower

from .managers import MatrixManager


class Matrix(models.Model):
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        related_name="matrices",
        verbose_name="proyecto",
    )
    name = models.CharField("nombre", max_length=150)
    is_active = models.BooleanField("activa", default=True)
    created_at = models.DateTimeField("creada el", auto_now_add=True)
    updated_at = models.DateTimeField("actualizada el", auto_now=True)

    objects = MatrixManager()

    class Meta:
        ordering = ["name"]
        verbose_name = "matriz"
        verbose_name_plural = "matrices"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "project",
                name="unique_matrix_name_per_project",
            ),
        ]

    def __str__(self) -> str:
        return self.name