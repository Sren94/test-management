import pytest
from django.urls import reverse

from apps.projects.models import Project, ProjectAssignment
from apps.teams.models import Membership

pytestmark = pytest.mark.django_db


def membership_of(user, team):
    return Membership.objects.get(user=user, team=team)


def current_users(project):
    current = ProjectAssignment.objects.current().filter(project=project)
    return sorted(a.user.username for a in current)


def test_deleting_the_instance_closes_the_assignments(scenario):
    membership_of(scenario.tester_in, scenario.web).delete()
    assert current_users(scenario.p_web) == []
    closed = ProjectAssignment.objects.closed().filter(project=scenario.p_web)
    assert [a.user.username for a in closed] == ["tester_in"]


def test_deleting_through_a_queryset_closes_the_assignments(scenario):
    Membership.objects.filter(user=scenario.tester_in, team=scenario.web).delete()
    assert current_users(scenario.p_web) == []


def test_a_bulk_delete_closes_everyones_assignments(scenario, assign_to_project):
    assign_to_project(scenario.p_web, scenario.lead_web)
    Membership.objects.filter(team=scenario.web).delete()
    assert current_users(scenario.p_web) == []
    assert ProjectAssignment.objects.closed().filter(project=scenario.p_web).count() == 2
    assert current_users(scenario.p_mobile) == ["tester_mobile"]


def test_deleting_from_the_django_admin_closes_the_assignments(sysadmin_client, scenario):
    membership = membership_of(scenario.tester_in, scenario.web)
    url = reverse("admin:teams_membership_delete", args=[membership.pk])
    response = sysadmin_client.post(url, {"post": "yes"})
    assert response.status_code == 302
    assert not Membership.objects.filter(pk=membership.pk).exists()
    assert current_users(scenario.p_web) == []


def test_assignments_in_other_teams_are_untouched(scenario, tester_role, assign_to_project):
    Membership.objects.assign(user=scenario.tester_in, team=scenario.mobile, role=tester_role)
    assign_to_project(scenario.p_mobile, scenario.tester_in)
    membership_of(scenario.tester_in, scenario.web).delete()
    assert current_users(scenario.p_web) == []
    assert current_users(scenario.p_mobile) == ["tester_in", "tester_mobile"]


def test_other_peoples_assignments_are_untouched(scenario, assign_to_project):
    assign_to_project(scenario.p_web, scenario.lead_web)
    membership_of(scenario.tester_in, scenario.web).delete()
    assert current_users(scenario.p_web) == ["lead_web"]


def test_deleting_a_membership_without_assignments_changes_nothing(scenario):
    membership_of(scenario.tester_out, scenario.web).delete()
    assert current_users(scenario.p_web) == ["tester_in"]


def test_already_closed_assignments_keep_their_original_date(scenario):
    assignment = ProjectAssignment.objects.get(project=scenario.p_web, user=scenario.tester_in)
    ProjectAssignment.objects.filter(pk=assignment.pk).close()
    assignment.refresh_from_db()
    first_date = assignment.removed_at
    membership_of(scenario.tester_in, scenario.web).delete()
    assignment.refresh_from_db()
    assert assignment.removed_at == first_date


def test_the_signal_also_covers_archived_projects(scenario):
    Project.objects.filter(pk=scenario.p_web.pk).archive()
    membership_of(scenario.tester_in, scenario.web).delete()
    assert current_users(scenario.p_web) == []


def test_the_count_is_left_on_the_instance(scenario):
    membership = membership_of(scenario.tester_in, scenario.web)
    membership.delete()
    assert membership.closed_assignments == 1


def test_remove_still_reports_how_many_assignments_were_closed(scenario):
    membership = membership_of(scenario.tester_in, scenario.web)
    assert Membership.objects.remove(membership) == 1
    assert Membership.objects.remove(membership_of(scenario.tester_out, scenario.web)) == 0