from django.db import models


class MatrixQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def archived(self):
        return self.filter(is_active=False)

    def of_project(self, project):
        return self.filter(project=project)

    def visible_to(self, user):
        """Matrices of the projects the user can see."""
        from apps.projects.models import Project

        return self.filter(project__in=Project.objects.visible_to(user).values("pk"))

    def manageable_by(self, user):
        """Matrices of the projects the user can manage (leaders and assigned testers)."""
        from apps.projects.models import Project

        return self.filter(project__in=Project.objects.manageable_by(user).values("pk"))


class MatrixManager(models.Manager.from_queryset(MatrixQuerySet)):
    def name_taken(self, project, name, exclude=None) -> bool:
        """True when the project already has a matrix with this name (case-insensitive)."""
        matrices = self.filter(project=project, name__iexact=name.strip())
        if exclude is not None and exclude.pk:
            matrices = matrices.exclude(pk=exclude.pk)
        return matrices.exists()

    def create_for(self, project, name):
        return self.create(project=project, name=name.strip())

    def rename(self, matrix, name):
        matrix.name = name.strip()
        matrix.save(update_fields=["name", "updated_at"])
        return matrix

    def archive(self, matrix):
        if matrix.is_active:
            matrix.is_active = False
            matrix.save(update_fields=["is_active", "updated_at"])
        return matrix

    def reactivate(self, matrix):
        if not matrix.is_active:
            matrix.is_active = True
            matrix.save(update_fields=["is_active", "updated_at"])
        return matrix