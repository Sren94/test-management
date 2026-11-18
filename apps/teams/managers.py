from django.db import models, transaction
from django.db.models import Count, Q
from django.utils import timezone


# --- Role -------------------------------------------------------------------
class RoleQuerySet(models.QuerySet):
    pass


class RoleManager(models.Manager.from_queryset(RoleQuerySet)):
    pass


# --- Team -------------------------------------------------------------------
class TeamQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def inactive(self):
        return self.filter(is_active=False)

    def search(self, term):
        """Case-insensitive search by team name."""
        if not term:
            return self
        return self.filter(name__icontains=term)

    def with_status(self, status):
        """status: 'active', 'inactive' or anything else (= all)."""
        if status == "active":
            return self.active()
        if status == "inactive":
            return self.inactive()
        return self

    def of_member(self, user):
        """Active teams the user belongs to, with any role."""
        return self.active().filter(memberships__user=user)

    def available_for(self, user):
        """Active teams the user does NOT belong to yet (valid destinations to move to)."""
        return self.active().exclude(memberships__user=user)

    def visible_to(self, user):
        """Active teams the user can pick in filters: all for admins, their own otherwise."""
        if user.is_superuser:
            return self.active()
        return self.of_member(user)

    def with_counts(self):
        """Adds leaders_count and testers_count (only active users) in one query."""
        # Imported here, not at the top: models.py imports this file, so a top-level
        # import of models.py would be circular.
        from .models import RoleName

        active_user = Q(memberships__user__is_active=True)
        return self.annotate(
            leaders_count=Count(
                "memberships",
                filter=active_user & Q(memberships__role__name=RoleName.LEADER),
            ),
            testers_count=Count(
                "memberships",
                filter=active_user & Q(memberships__role__name=RoleName.TESTER),
            ),
        )

    def deactivate(self):
        return self.update(is_active=False, updated_at=timezone.now())

    def activate(self):
        return self.update(is_active=True, updated_at=timezone.now())


class TeamManager(models.Manager.from_queryset(TeamQuerySet)):
    def name_exists(self, name, exclude_pk=None):
        """True if another team already uses this name (ignoring upper/lower case)."""
        return self.filter(name__iexact=name).exclude(pk=exclude_pk).exists()


# --- Membership -------------------------------------------------------------
class MembershipQuerySet(models.QuerySet):
    def active(self):
        """Only memberships whose user AND team are active."""
        return self.filter(user__is_active=True, team__is_active=True)

    def with_details(self):
        """Loads team and role in the same query (no extra query per row)."""
        return self.select_related("team", "role")

    def current(self):
        """What the header shows: active memberships, with details, by team name."""
        return self.active().with_details().order_by("team__name")

    def by_role(self):
        """Active memberships ordered by role, then team (for grouping by role)."""
        return self.active().with_details().order_by("role__name", "team__name")

    def roster(self, team):
        """Everyone in a team (also inactive users), leaders first."""
        return (
            self.filter(team=team)
            .select_related("user", "role")
            .order_by("role__name", "user__first_name", "user__last_name")
        )

    def set_role(self, role):
        """Changes the role of these memberships (only the matching rows)."""
        return self.update(role=role)


class MembershipManager(models.Manager.from_queryset(MembershipQuerySet)):
    def assign(self, *, user, team, role):
        """Puts a user in a team with a role. The role belongs to this team only."""
        return self.create(user=user, team=team, role=role)

    @transaction.atomic
    def remove(self, membership):
        """Takes a user out of a team and closes their project assignments there.

        Only the assignments to projects of THIS team are closed (they stay in the
        history). Assignments in other teams are untouched. Returns how many were
        closed. Everything happens in one transaction.
        """
        # Imported here: projects depends on teams, so a top-level import would be circular.
        from apps.projects.models import ProjectAssignment

        closed = ProjectAssignment.objects.filter(
            project__team=membership.team, user=membership.user
        ).close()
        membership.delete()
        return closed

    @transaction.atomic
    def move(self, membership, *, to_team, role):
        """Moves a user to another team in one transaction.

        Removes them from the current team (closing their assignments there) and
        adds them to `to_team` with `role`. Returns (new_membership, closed) or
        None if the destination is invalid: the same team, an inactive team, or a
        team the user already belongs to. Nothing changes in that case.
        """
        user = membership.user
        if (
            to_team.pk == membership.team_id
            or not to_team.is_active
            or self.filter(user=user, team=to_team).exists()
        ):
            return None
        closed = self.remove(membership)
        return self.create(user=user, team=to_team, role=role), closed