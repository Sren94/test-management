from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.utils.translation import gettext_lazy as _

from apps.projects.models import ProjectAssignment
from apps.teams.models import Membership

from .models import User


class UserCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")


class UserEditForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User


class MembershipInline(admin.TabularInline):
    """The teams of the user and the role he or she has in each one."""

    model = Membership
    extra = 0
    verbose_name_plural = "Equipos y roles"


class AssignmentInline(admin.TabularInline):
    """The projects the user is (or was) assigned to."""

    model = ProjectAssignment
    extra = 0
    raw_id_fields = ("project",)
    verbose_name_plural = "Proyectos asignados"


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    add_form = UserCreationForm
    form = UserEditForm
    list_display = ("username", "first_name", "last_name", "email", "is_superuser", "is_active")
    list_filter = ("is_superuser", "is_active")
    inlines = [MembershipInline, AssignmentInline]
    fieldsets = DjangoUserAdmin.fieldsets + (
        (_("Access"), {"fields": ("must_change_password",)}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        (None, {"classes": ("wide",), "fields": ("first_name", "last_name", "email")}),
    )

    def get_inline_instances(self, request, obj=None):
        # the teams and projects are added once the user exists
        return super().get_inline_instances(request, obj) if obj else []