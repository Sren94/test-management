from django.contrib import admin

from .models import ExportDefectsByLegacy, ExportEventsByLegacy, ExportGeneralStatus, ExportTitles


@admin.register(ExportTitles)
class ExportTitlesAdmin(admin.ModelAdmin):
    list_display = ("matrix", "execution_report_title", "important_notes_title", "updated_at")
    search_fields = ("matrix__name", "execution_report_title", "important_notes_title")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    readonly_fields = ("updated_at",)


@admin.register(ExportGeneralStatus)
class ExportGeneralStatusAdmin(admin.ModelAdmin):
    list_display = ("matrix", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("matrix__name",)
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    readonly_fields = ("updated_at",)


@admin.register(ExportEventsByLegacy)
class ExportEventsByLegacyAdmin(admin.ModelAdmin):
    list_display = ("matrix", "slot", "legacy", "events_count", "hours")
    search_fields = ("matrix__name", "legacy")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    readonly_fields = ("updated_at",)


@admin.register(ExportDefectsByLegacy)
class ExportDefectsByLegacyAdmin(admin.ModelAdmin):
    list_display = ("matrix", "slot", "legacy", "defects_count", "days_attended")
    search_fields = ("matrix__name", "legacy")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    readonly_fields = ("updated_at",)