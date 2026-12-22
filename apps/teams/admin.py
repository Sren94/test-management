from django.contrib import admin

from apps.projects.models import Project

from .models import Membership, Role, RoleName, Team

# Names the code relies on: they cannot be renamed or deleted from the admin.
PROTECTED_ROLES = {RoleName.LEADER, RoleName.TESTER}


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "memberships_count")
    search_fields = ("name",)
    actions = None  # disables bulk delete, which would skip the protection below

    @admin.display(description="Memberships")
    def memberships_count(self, obj):
        return obj.memberships.count()

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.name in PROTECTED_ROLES:
            return ("name",)
        return ()

    def has_delete_permission(self, request, obj=None):
        if obj and obj.name in PROTECTED_ROLES:
            return False
        return super().has_delete_permission(request, obj)


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 1


class ProjectLinkInline(admin.TabularInline):
    """The projects of the team: a read-only list with a link to each one."""

    model = Project
    fields = ("sisap_folio", "name", "is_active")
    readonly_fields = fields
    extra = 0
    max_num = 0
    can_delete = False
    show_change_link = True
    verbose_name_plural = "Proyectos del equipo"


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    search_fields = ("name",)
    inlines = [MembershipInline, ProjectLinkInline]


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "team", "role")
    list_filter = ("team", "role")
    search_fields = ("user__username", "team__name")