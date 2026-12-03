from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    # Users
    path("users/", views.UserListView.as_view(), name="user_list"),
    path("users/new/", views.UserCreateView.as_view(), name="user_create"),
    path("users/<int:pk>/edit/", views.UserUpdateView.as_view(), name="user_edit"),
    path("users/<int:pk>/toggle/", views.UserToggleActiveView.as_view(), name="user_toggle"),
    # Teams
    path("teams/", views.TeamListView.as_view(), name="team_list"),
    path("teams/new/", views.TeamCreateView.as_view(), name="team_create"),
    path("teams/<int:pk>/edit/", views.TeamUpdateView.as_view(), name="team_edit"),
    path("teams/<int:pk>/toggle/", views.TeamToggleActiveView.as_view(), name="team_toggle"),
    path("teams/<int:pk>/", views.TeamDetailView.as_view(), name="team_detail"),
    path(
        "teams/<int:pk>/members/<int:membership_pk>/role/",
        views.MembershipRoleView.as_view(),
        name="membership_role",
    ),
    path(
        "teams/<int:pk>/members/<int:membership_pk>/remove/",
        views.MembershipRemoveView.as_view(),
        name="membership_remove",
    ),
        path(
        "users/<int:pk>/reset-password/",
        views.UserResetPasswordView.as_view(),
        name="user_reset_password",
    ),
    path(
        "teams/<int:pk>/members/<int:membership_pk>/move/",
        views.MembershipMoveView.as_view(),
        name="membership_move",
    ),
]