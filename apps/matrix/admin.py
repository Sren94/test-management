from django import forms
from django.contrib import admin
from django.db.models import Count
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import Truncator

from apps.exports.models import (
    ExportDefectsByLegacy,
    ExportEventsByLegacy,
    ExportGeneralStatus,
    ExportTitles,
)

from .models import (
    Matrix,
    MatrixCase,
    MatrixChangeRequest,
    MatrixDefect,
    MatrixEvent,
    MatrixExecutionHistory,
    MatrixExecutionPassedCase,
    MatrixInvoice,
    MatrixNote,
    MatrixStep,
    MatrixSupply,
)


def short(text, size=60):
    return Truncator(text or "").chars(size)


def changelist_url(model, query):
    """The list of a model in the admin, filtered (query is like "matrix__id__exact=3")."""
    meta = model._meta
    return reverse(f"admin:{meta.app_label}_{meta.model_name}_changelist") + "?" + query


class WideTextMixin:
    """Shows the long text fields (notes, descriptions) in a text area, not in one line."""

    wide_text_fields = ()

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field is not None and db_field.name in self.wide_text_fields:
            field.widget = forms.Textarea(attrs={"rows": 3, "cols": 80})
        return field


# --- what a matrix holds, edited inside the matrix ---------------------------------
class ExportTitlesInline(admin.StackedInline):
    model = ExportTitles
    extra = 0
    classes = ("collapse",)


class ExportGeneralStatusInline(admin.StackedInline):
    model = ExportGeneralStatus
    extra = 0
    classes = ("collapse",)


class ExportEventsByLegacyInline(admin.TabularInline):
    model = ExportEventsByLegacy
    extra = 0
    classes = ("collapse",)


class ExportDefectsByLegacyInline(admin.TabularInline):
    model = ExportDefectsByLegacy
    extra = 0
    classes = ("collapse",)


class NoteInline(WideTextMixin, admin.StackedInline):
    model = MatrixNote
    extra = 0
    classes = ("collapse",)
    wide_text_fields = ("important_notes", "next_steps", "responsible")


class EventInline(WideTextMixin, admin.StackedInline):
    model = MatrixEvent
    extra = 0
    classes = ("collapse",)
    wide_text_fields = ("description",)


class DefectInline(WideTextMixin, admin.StackedInline):
    model = MatrixDefect
    extra = 0
    classes = ("collapse",)
    wide_text_fields = ("description",)


class ChangeRequestInline(WideTextMixin, admin.StackedInline):
    model = MatrixChangeRequest
    extra = 0
    classes = ("collapse",)
    wide_text_fields = ("description",)


class InvoiceInline(WideTextMixin, admin.StackedInline):
    model = MatrixInvoice
    extra = 0
    classes = ("collapse",)
    wide_text_fields = ("comments",)


class ExecutionHistoryInline(admin.TabularInline):
    model = MatrixExecutionHistory
    extra = 0
    classes = ("collapse",)


@admin.register(Matrix)
class MatrixAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "is_active", "cases_count", "created_at")
    list_filter = ("is_active", "project__team")
    search_fields = ("name", "project__name", "project__sisap_folio")
    list_select_related = ("project",)
    raw_id_fields = ("project",)
    readonly_fields = ("created_at", "updated_at", "cases_link")
    inlines = [
        ExportGeneralStatusInline,
        ExportTitlesInline,
        ExportEventsByLegacyInline,
        ExportDefectsByLegacyInline,
        NoteInline,
        EventInline,
        DefectInline,
        ChangeRequestInline,
        InvoiceInline,
        ExecutionHistoryInline,
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_cases=Count("cases", distinct=True))

    @admin.display(description="Casos", ordering="_cases")
    def cases_count(self, obj):
        return obj._cases

    @admin.display(description="Casos de la matriz")
    def cases_link(self, obj):
        if not obj.pk:
            return "-"
        url = changelist_url(MatrixCase, f"matrix__id__exact={obj.pk}")
        return format_html('<a href="{}">{} casos (ver y editar)</a>', url, obj.cases.count())


# --- the cases, their steps and their supplies -------------------------------------
class MatrixSupplyInline(admin.TabularInline):
    model = MatrixSupply
    extra = 0


@admin.register(MatrixCase)
class MatrixCaseAdmin(admin.ModelAdmin):
    list_display = ("number", "name_preview", "matrix", "status", "channel_region", "position")
    list_filter = ("status", "phase", "channel_region", "matrix")
    search_fields = ("number", "name", "matrix__name")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    list_per_page = 50
    readonly_fields = ("steps_link",)
    inlines = [MatrixSupplyInline]

    @admin.display(description="Nombre")
    def name_preview(self, obj):
        return short(obj.name)

    @admin.display(description="Pasos del caso")
    def steps_link(self, obj):
        if not obj.pk:
            return "-"
        url = changelist_url(MatrixStep, f"case__id__exact={obj.pk}")
        return format_html('<a href="{}">{} pasos (ver y editar)</a>', url, obj.steps.count())


@admin.register(MatrixStep)
class MatrixStepAdmin(admin.ModelAdmin):
    list_display = ("case_number", "step_id", "position", "case")
    search_fields = ("case_number", "step_id", "name")
    list_select_related = ("case",)
    raw_id_fields = ("case",)
    list_per_page = 50


@admin.register(MatrixSupply)
class MatrixSupplyAdmin(admin.ModelAdmin):
    list_display = ("case", "curp", "dn", "iccid", "imei", "sku", "rfc")
    search_fields = ("curp", "dn", "iccid", "imei", "sku", "rfc", "case__number")
    list_select_related = ("case",)
    raw_id_fields = ("case",)
    list_per_page = 50


# --- the rest of what a matrix holds, also reachable on its own --------------------
@admin.register(MatrixNote)
class MatrixNoteAdmin(WideTextMixin, admin.ModelAdmin):
    list_display = ("date", "matrix", "note_preview", "responsible")
    list_filter = ("date",)
    search_fields = ("important_notes", "next_steps", "responsible", "matrix__name")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    wide_text_fields = ("important_notes", "next_steps", "responsible")

    @admin.display(description="Notas importantes")
    def note_preview(self, obj):
        return short(obj.important_notes)


@admin.register(MatrixEvent)
class MatrixEventAdmin(WideTextMixin, admin.ModelAdmin):
    list_display = ("start_date", "matrix", "event_id", "status", "phase", "description_preview")
    list_filter = ("status", "phase", "start_date")
    search_fields = ("event_id", "description", "legacy", "solution_owner", "matrix__name")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    wide_text_fields = ("description",)

    @admin.display(description="Descripción")
    def description_preview(self, obj):
        return short(obj.description)


@admin.register(MatrixDefect)
class MatrixDefectAdmin(WideTextMixin, admin.ModelAdmin):
    list_display = ("start_date", "matrix", "defect_id", "status", "priority", "description_preview")
    list_filter = ("status", "phase", "priority", "start_date")
    search_fields = ("defect_id", "description", "legacy", "solution_owner", "matrix__name")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    wide_text_fields = ("description",)

    @admin.display(description="Descripción")
    def description_preview(self, obj):
        return short(obj.description)


@admin.register(MatrixChangeRequest)
class MatrixChangeRequestAdmin(WideTextMixin, admin.ModelAdmin):
    list_display = ("start_date", "matrix", "request_id", "status", "phase", "description_preview")
    list_filter = ("status", "phase", "start_date")
    search_fields = ("request_id", "description", "legacy", "solution_owner", "matrix__name")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    wide_text_fields = ("description",)

    @admin.display(description="Descripción")
    def description_preview(self, obj):
        return short(obj.description)


@admin.register(MatrixInvoice)
class MatrixInvoiceAdmin(WideTextMixin, admin.ModelAdmin):
    list_display = ("test_date", "matrix", "test_id", "account", "region", "cycle")
    list_filter = ("region", "test_date")
    search_fields = ("test_id", "account", "comments", "matrix__name")
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)
    wide_text_fields = ("comments",)


@admin.register(MatrixExecutionHistory)
class MatrixExecutionHistoryAdmin(admin.ModelAdmin):
    list_display = ("date", "matrix", "start_time", "end_time")
    list_filter = ("date",)
    search_fields = ("matrix__name",)
    list_select_related = ("matrix",)
    raw_id_fields = ("matrix",)


@admin.register(MatrixExecutionPassedCase)
class MatrixExecutionPassedCaseAdmin(admin.ModelAdmin):
    list_display = ("case_number", "matrix", "record")
    search_fields = ("case_number", "matrix__name")
    list_select_related = ("matrix", "record")
    raw_id_fields = ("matrix", "record")