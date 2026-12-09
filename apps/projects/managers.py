from django.db import models, transaction
from django.db.models import BooleanField, Count, ExpressionWrapper, Exists, OuterRef, Q, Value
from django.utils import timezone


# --- Project ----------------------------------------------------------------
class ProjectQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def archived(self):
        return self.filter(is_active=False)

    def archive(self):
        """Archives the active projects of this queryset. Returns how many changed."""
        return self.filter(is_active=True).update(is_active=False, updated_at=timezone.now())

    def reactivate(self):
        """Reactivates the archived projects of this queryset. Returns how many changed."""
        return self.filter(is_active=False).update(is_active=True, updated_at=timezone.now())

    def search(self, term):
        """Case-insensitive search by name or SISAP folio."""
        if not term:
            return self
        return self.filter(Q(name__icontains=term) | Q(sisap_folio__icontains=term))

    def for_team(self, team):
        """Only the projects of one team (None = no filter)."""
        if team is None:
            return self
        return self.filter(team=team)

    def with_details(self):
        """Loads team and creator in the same query (no extra query per row)."""
        return self.select_related("team", "created_by")

    def with_assignee_count(self):
        """Adds assignees_count: people currently assigned."""
        return self.annotate(
            assignees_count=Count("assignments", filter=Q(assignments__removed_at__isnull=True))
        )

    def with_user_flags(self, user):
        """Adds is_assigned and can_manage for this user, in the same query."""
        from apps.teams.models import Membership, RoleName

        from .models import ProjectAssignment

        is_assigned = Exists(
            ProjectAssignment.objects.current().filter(project=OuterRef("pk"), user=user)
        )
        if user.is_superuser:
            can_manage = Value(True, output_field=BooleanField())
        else:
            leads_the_team = Exists(
                Membership.objects.filter(
                    team=OuterRef("team"), user=user, role__name=RoleName.LEADER
                )
            )
            can_manage = ExpressionWrapper(
                leads_the_team | is_assigned, output_field=BooleanField()
            )
        return self.annotate(is_assigned=is_assigned, can_manage=can_manage)

    def visible_to(self, user):
        """Projects the user can SEE: every project of the teams they belong to.

        Admins see all. Projects of inactive teams are hidden from everyone else.
        """
        from apps.teams.models import Membership

        if user.is_superuser:
            return self
        in_team = Membership.objects.filter(team=OuterRef("team"), user=user)
        return self.filter(team__is_active=True).filter(Exists(in_team))

    def manageable_by(self, user):
        """Projects the user can EDIT, archive and assign people to.

        - Admin: all.
        - Leader: every project of the teams where they are leader (per team).
        - Anyone else: only the projects they are currently assigned to.
        """
        from apps.teams.models import Membership, RoleName

        from .models import ProjectAssignment

        if user.is_superuser:
            return self
        leads_the_team = Membership.objects.filter(
            team=OuterRef("team"), user=user, role__name=RoleName.LEADER
        )
        is_assigned = ProjectAssignment.objects.current().filter(
            project=OuterRef("pk"), user=user
        )
        return self.visible_to(user).filter(Exists(leads_the_team) | Exists(is_assigned))


class ProjectManager(models.Manager.from_queryset(ProjectQuerySet)):
    @transaction.atomic
    def create_with_creator(
        self, *, name, sisap_folio, team, created_by, test_ticket="", supplies_folio=""
    ):
        """Creates the project and assigns its creator, in one transaction."""
        from .models import ProjectAssignment

        project = self.create(
            name=name,
            sisap_folio=sisap_folio,
            test_ticket=test_ticket,
            supplies_folio=supplies_folio,
            team=team,
            created_by=created_by,
        )
        ProjectAssignment.objects.create(
            project=project, user=created_by, reason="Creador del proyecto"
        )
        return project


# --- ProjectAssignment ------------------------------------------------------
class ProjectAssignmentQuerySet(models.QuerySet):
    def current(self):
        """Assignments that are still in force (not closed)."""
        return self.filter(removed_at__isnull=True)

    def closed(self):
        """Assignments that were closed: the history."""
        return self.filter(removed_at__isnull=False)

    def with_user(self):
        """Loads the user and orders by name."""
        return self.select_related("user").order_by("user__first_name", "user__last_name")

    def close(self):
        """Closes these assignments but keeps them as history. Returns how many changed."""
        return self.filter(removed_at__isnull=True).update(removed_at=timezone.now())

    def of_membership(self, membership):
        """The assignments that depend on a team membership: the person's assignments
        to the projects of that same team."""
        return self.filter(project__team_id=membership.team_id, user_id=membership.user_id)


class ProjectAssignmentManager(models.Manager.from_queryset(ProjectAssignmentQuerySet)):
    def candidates(self, project):
        """Users that can be assigned: active members of the project's team,
        not currently assigned. Admins never appear (they belong to no team)."""
        from django.contrib.auth import get_user_model

        assigned = self.current().filter(project=project).values("user")
        return (
            get_user_model()
            .objects.active()
            .filter(memberships__team=project.team)
            .exclude(pk__in=assigned)
            .order_by("first_name", "last_name")
        )

    @transaction.atomic
    def assign(self, *, project, user, reason=""):
        """Assigns the user to the project, with the reason why.

        Returns None if the user is not an active member of the project's team
        or is already assigned.
        """
        if not self.candidates(project).filter(pk=user.pk).exists():
            return None
        return self.create(project=project, user=user, reason=reason)