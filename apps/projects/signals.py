from django.db.models.signals import pre_delete
from django.dispatch import receiver

from apps.teams.models import Membership

from .models import ProjectAssignment


@receiver(pre_delete, sender=Membership)
def close_project_assignments(sender, instance, **kwargs):
    """Whenever a membership is deleted (panel, Django admin, shell, bulk delete),
    close the person's assignments to the projects of that team. They stay as history.

    The count is left on the instance so callers can report it.
    """
    instance.closed_assignments = ProjectAssignment.objects.of_membership(instance).close()