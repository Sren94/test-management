import pytest
from django.urls import reverse

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

DATA = {
    "username": "prueba",
    "first_name": "Pru",
    "last_name": "Eba",
    "email": "Prueba@Example.com",
}


def test_create_user(sysadmin_client):
    response = sysadmin_client.post(reverse("panel:user_create"), DATA)
    assert response.status_code == 302
    user = User.objects.get(username="prueba")
    assert user.check_password("prueba")
    assert user.must_change_password is True
    assert user.email == "prueba@example.com"
    assert not user.memberships.exists()


def test_create_user_allows_an_email_already_used_by_another_user(sysadmin_client, make_user):
    make_user("existing", email="prueba@example.com")
    response = sysadmin_client.post(
        reverse("panel:user_create"), {**DATA, "email": "PRUEBA@EXAMPLE.COM"}
    )
    assert response.status_code == 302
    assert User.objects.filter(email="prueba@example.com").count() == 2


def test_create_user_rejects_usernames_with_spaces(sysadmin_client):
    response = sysadmin_client.post(
        reverse("panel:user_create"), {**DATA, "username": "Luis Rene"}
    )
    assert response.status_code == 200
    assert not User.objects.filter(first_name="Pru").exists()


def test_edit_user_changes_data_but_not_the_username(sysadmin_client, make_user):
    user = make_user("ana")
    response = sysadmin_client.post(
        reverse("panel:user_edit", args=[user.pk]),
        {"first_name": "Anita", "last_name": "Nueva", "email": "nueva@example.com"},
    )
    assert response.status_code == 302
    user.refresh_from_db()
    assert (user.username, user.first_name, user.email) == ("ana", "Anita", "nueva@example.com")


def test_toggle_deactivates_and_reactivates(sysadmin_client, make_user):
    user = make_user("ana")
    url = reverse("panel:user_toggle", args=[user.pk])
    sysadmin_client.post(url)
    user.refresh_from_db()
    assert user.is_active is False
    sysadmin_client.post(url)
    user.refresh_from_db()
    assert user.is_active is True


def test_admin_cannot_deactivate_themselves(sysadmin_client, sysadmin):
    sysadmin_client.post(reverse("panel:user_toggle", args=[sysadmin.pk]))
    sysadmin.refresh_from_db()
    assert sysadmin.is_active is True


def test_reset_password_shows_a_temporary_password_once(sysadmin_client, make_user):
    user = make_user("ana")
    response = sysadmin_client.post(reverse("panel:user_reset_password", args=[user.pk]))
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    temp = response.context["temp_password"]
    user.refresh_from_db()
    assert len(temp) == 10
    assert user.check_password(temp)
    assert not user.check_password("ana")
    assert user.must_change_password is True


def test_reset_password_needs_post(sysadmin_client, make_user):
    user = make_user("ana")
    assert sysadmin_client.get(reverse("panel:user_reset_password", args=[user.pk])).status_code == 405


def test_reset_password_is_blocked_for_self_and_inactive_users(
    sysadmin_client, sysadmin, make_user
):
    inactive = make_user("off", is_active=False)
    for target in (sysadmin, inactive):
        response = sysadmin_client.post(reverse("panel:user_reset_password", args=[target.pk]))
        assert response.status_code == 302
    sysadmin.refresh_from_db()
    inactive.refresh_from_db()
    assert sysadmin.check_password("Admin-pass-1")
    assert inactive.check_password("off")


def test_user_list_search(sysadmin_client, make_user):
    make_user("ana")
    make_user("beto")
    response = sysadmin_client.get(reverse("panel:user_list"), {"q": "ana"})
    assert [u.username for u in response.context["users"]] == ["ana"]
# --- creating admins --------------------------------------------------------
def create_admin_data(**overrides):
    return {**DATA, "is_admin": "on", **overrides}


def test_create_admin_shows_a_temporary_password_once(sysadmin_client):
    response = sysadmin_client.post(reverse("panel:user_create"), create_admin_data())
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    temp = response.context["temp_password"]
    user = User.objects.get(username="prueba")
    assert user.is_superuser and user.is_staff
    assert user.check_password(temp)
    assert not user.check_password("prueba")
    assert user.must_change_password is True


def test_a_regular_user_is_not_an_admin_when_the_box_is_not_checked(sysadmin_client):
    sysadmin_client.post(reverse("panel:user_create"), DATA)
    user = User.objects.get(username="prueba")
    assert user.is_superuser is False
    assert user.check_password("prueba")


def test_the_new_admin_must_change_the_password_before_using_the_panel(sysadmin_client, client):
    response = sysadmin_client.post(reverse("panel:user_create"), create_admin_data())
    temp = response.context["temp_password"]
    assert client.login(username="prueba", password=temp)
    response = client.get(reverse("panel:user_list"))
    assert response.status_code == 302
    assert response["Location"] == reverse("accounts:password_change")


def test_an_admin_created_in_the_panel_is_never_offered_for_teams(sysadmin_client, make_team):
    sysadmin_client.post(reverse("panel:user_create"), create_admin_data())
    team = make_team("QA Web")
    response = sysadmin_client.get(reverse("panel:team_detail", args=[team.pk]))
    offered = [u.username for u in response.context["add_form"].fields["user"].queryset]
    assert "prueba" not in offered


def test_a_non_admin_cannot_create_an_admin(login, make_user):
    response = login(make_user("ana")).post(reverse("panel:user_create"), create_admin_data())
    assert response.status_code == 403
    assert not User.objects.filter(username="prueba").exists()


def test_the_create_form_shows_the_admin_checkbox(sysadmin_client):
    response = sysadmin_client.get(reverse("panel:user_create"))
    assert "Es administrador" in response.content.decode()
    assert 'name="is_admin"' in response.content.decode()


def test_the_admin_checkbox_is_not_shown_when_editing(sysadmin_client, make_user):
    user = make_user("ana")
    response = sysadmin_client.get(reverse("panel:user_edit", args=[user.pk]))
    page = response.content.decode()
    assert 'name="is_admin"' not in page
    assert "Es administrador" not in page