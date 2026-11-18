import pytest
from django.urls import reverse

from apps.projects.models import Project, ProjectAssignment
from apps.teams.models import Membership, Team

pytestmark = pytest.mark.django_db


def membership_of(user, team):
    return Membership.objects.get(user=user, team=team)


def current_users(project):
    current = ProjectAssignment.objects.current().filter(project=project)
    return sorted(a.user.username for a in current)


def team_names(queryset):
    return sorted(team.name for team in queryset)


# --- the manager ------------------------------------------------------------
def test_move_changes_team_and_role_in_one_operation(scenario, leader_role):
    new, closed = Membership.objects.move(
        membership_of(scenario.tester_in, scenario.web),
        to_team=scenario.mobile,
        role=leader_role,
    )
    assert closed == 1
    assert (new.user, new.team, new.role) == (scenario.tester_in, scenario.mobile, leader_role)
    assert not Membership.objects.filter(user=scenario.tester_in, team=scenario.web).exists()


def test_move_closes_the_assignments_of_the_old_team_only(scenario, make_team, tester_role, assign_to_project):
    other = make_team("QA API")
    Membership.objects.assign(user=scenario.tester_in, team=other, role=tester_role)
    api_project = Project.objects.create(team=other, name="Api", sisap_folio="A-1")
    assign_to_project(api_project, scenario.tester_in)
    Membership.objects.move(
        membership_of(scenario.tester_in, scenario.web), to_team=scenario.mobile, role=tester_role
    )
    assert current_users(scenario.p_web) == []
    assert current_users(api_project) == ["tester_in"]


def test_move_keeps_the_history_and_gives_no_projects_in_the_new_team(scenario, tester_role):
    Membership.objects.move(
        membership_of(scenario.tester_in, scenario.web), to_team=scenario.mobile, role=tester_role
    )
    history = ProjectAssignment.objects.closed().filter(project=scenario.p_web)
    assert [a.user.username for a in history] == ["tester_in"]
    assert current_users(scenario.p_mobile) == ["tester_mobile"]
    assert list(Project.objects.manageable_by(scenario.tester_in)) == []
    assert [p.name for p in Project.objects.visible_to(scenario.tester_in)] == ["Proyecto Movil"]


def test_move_rejects_invalid_destinations_and_changes_nothing(scenario, tester_role, make_team):
    membership = membership_of(scenario.tester_in, scenario.web)
    inactive = make_team("Dead", is_active=False)
    Membership.objects.assign(user=scenario.tester_in, team=scenario.mobile, role=tester_role)
    for destination in (scenario.web, inactive, scenario.mobile):
        assert Membership.objects.move(membership, to_team=destination, role=tester_role) is None
    assert Membership.objects.filter(user=scenario.tester_in, team=scenario.web).exists()
    assert current_users(scenario.p_web) == ["tester_in"]


def test_available_for_lists_active_teams_where_the_user_is_not_a_member(scenario, make_team):
    make_team("Dead", is_active=False)
    make_team("QA API")
    assert team_names(Team.objects.available_for(scenario.tester_in)) == ["QA API", "QA Movil"]


# --- through the panel ------------------------------------------------------
def move_url(team, membership):
    return reverse("panel:membership_move", args=[team.pk, membership.pk])


def test_the_move_page_opens_and_only_offers_valid_teams(sysadmin_client, scenario, make_team):
    make_team("QA API")
    make_team("Dead", is_active=False)
    membership = membership_of(scenario.tester_in, scenario.web)
    response = sysadmin_client.get(move_url(scenario.web, membership))
    assert response.status_code == 200
    offered = team_names(response.context["form"].fields["team"].queryset)
    assert offered == ["QA API", "QA Movil"]
    assert response.context["form"].fields["role"].initial == membership.role


def test_moving_through_the_panel(sysadmin_client, scenario, tester_role):
    membership = membership_of(scenario.tester_in, scenario.web)
    response = sysadmin_client.post(
        move_url(scenario.web, membership),
        {"team": scenario.mobile.pk, "role": tester_role.pk},
        follow=True,
    )
    assert response.redirect_chain[-1][0] == reverse("panel:team_detail", args=[scenario.web.pk])
    assert Membership.objects.filter(user=scenario.tester_in, team=scenario.mobile).exists()
    assert current_users(scenario.p_web) == []
    text = " ".join(str(m) for m in response.context["messages"])
    assert "fue movido de QA Web a QA Movil" in text
    assert "Se cerraron 1 asignación" in text


def test_the_panel_rejects_a_team_where_the_person_already_is(sysadmin_client, scenario, tester_role):
    membership = membership_of(scenario.tester_in, scenario.web)
    response = sysadmin_client.post(
        move_url(scenario.web, membership), {"team": scenario.web.pk, "role": tester_role.pk}
    )
    assert response.status_code == 200
    assert Membership.objects.filter(pk=membership.pk).exists()


def test_the_move_page_says_so_when_there_is_nowhere_to_go(sysadmin_client, scenario):
    membership = membership_of(scenario.tester_in, scenario.web)
    Team.objects.filter(pk=scenario.mobile.pk).deactivate()
    response = sysadmin_client.get(move_url(scenario.web, membership))
    assert "No hay otros equipos activos" in response.content.decode()


def test_only_admins_can_move_people(login, client, scenario, tester_role):
    membership = membership_of(scenario.tester_in, scenario.web)
    url = move_url(scenario.web, membership)
    data = {"team": scenario.mobile.pk, "role": tester_role.pk}
    assert client.post(url, data).status_code == 302
    assert login(scenario.lead_web).get(url).status_code == 403
    assert login(scenario.lead_web).post(url, data).status_code == 403
    assert Membership.objects.filter(pk=membership.pk).exists()


def test_a_membership_cannot_be_moved_through_another_team(sysadmin_client, scenario, tester_role):
    membership = membership_of(scenario.tester_in, scenario.web)
    response = sysadmin_client.post(
        move_url(scenario.mobile, membership), {"team": scenario.mobile.pk, "role": tester_role.pk}
    )
    assert response.status_code == 404


def test_the_team_page_shows_the_move_button(sysadmin_client, scenario):
    response = sysadmin_client.get(reverse("panel:team_detail", args=[scenario.web.pk]))
    assert ">Mover</a>" in response.content.decode()