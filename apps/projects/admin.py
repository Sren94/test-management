from django.contrib import admin

from apps.matrix.models import Matrix

from .models import Project, ProjectAssignment


class ProjectAssignmentInline(admin.TabularInline):
    model = ProjectAssignment
    extra = 0


class MatrixLinkInline(admin.TabularInline):
    """The matrices of the project: a read-only list with a link to each one."""

    model = Matrix
    fields = ("name", "is_active", "created_at")
    readonly_fields = fields
    extra = 0
    max_num = 0
    can_delete = False
    show_change_link = True
    verbose_name_plural = "Matrices del proyecto"


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("sisap_folio", "name", "team", "is_active", "created_at")
    list_filter = ("is_active", "team")
    search_fields = ("name", "sisap_folio")
    list_select_related = ("team",)
    raw_id_fields = ("created_by",)
    readonly_fields = ("created_at", "updated_at")
    inlines = [ProjectAssignmentInline, MatrixLinkInline]


@admin.register(ProjectAssignment)
class ProjectAssignmentAdmin(admin.ModelAdmin):
    list_display = ("project", "user", "assigned_at", "removed_at")
    list_filter = (("removed_at", admin.EmptyFieldListFilter), "project__team")
    search_fields = ("project__name", "project__sisap_folio", "user__username")
    list_select_related = ("project", "user")
    raw_id_fields = ("project", "user")
    readonly_fields = ("assigned_at",)