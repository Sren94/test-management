from django import forms
from django.forms import modelform_factory

from .models import (
    Matrix,
    MatrixCase,
    MatrixChangeRequest,
    MatrixDefect,
    MatrixEvent,
    MatrixExecutionHistory,
    MatrixInvoice,
    MatrixNote,
    MatrixSupply,
)

# Fields of a case that the team edits by hand (autosaved from the detail page).
EDITABLE_CASE_FIELDS = ("channel_region", "jira_id", "status", "execution_date", "comment")

# Fields of a supply that the team edits by hand (autosaved from the supplies page).
EDITABLE_SUPPLY_FIELDS = ("curp", "dn", "iccid", "imei", "sku", "rfc")

# Fields of an important note that the team edits by hand (autosaved from the notes page).
EDITABLE_NOTE_FIELDS = ("date", "important_notes", "next_steps", "responsible")

# Fields of an event that the team edits by hand (autosaved from the events page).
EDITABLE_EVENT_FIELDS = (
    "phase",
    "category",
    "description",
    "event_id",
    "affected_cp",
    "legacy",
    "solution_owner",
    "status",
    "start_date",
    "end_date",
    "solution_time",
    "start_time",
    "end_time",
    "total_time",
)

# Fields of a defect that the team edits by hand (autosaved from the defects page).
EDITABLE_DEFECT_FIELDS = (
    "phase",
    "category",
    "description",
    "defect_id",
    "affected_cp",
    "legacy",
    "solution_owner",
    "status",
    "start_date",
    "end_date",
    "solution_time",
    "priority",
)

# Fields of a change request that the team edits by hand (autosaved from its page).
EDITABLE_CHANGE_REQUEST_FIELDS = (
    "phase",
    "category",
    "description",
    "request_id",
    "affected_cp",
    "legacy",
    "solution_owner",
    "status",
    "start_date",
    "end_date",
    "solution_time",
)

# Fields of a record of the execution history that the team edits by hand (autosaved from its page).
EDITABLE_EXECUTION_HISTORY_FIELDS = ("date", "start_time", "end_time")

# Fields of an invoice that the team edits by hand (autosaved from the invoices page).
EDITABLE_INVOICE_FIELDS = (
    "test_id",
    "line_data",
    "account",
    "region",
    "cycle",
    "cutoff_date",
    "test_date",
    "requested",
    "comments",
)


class MatrixForm(forms.ModelForm):
    class Meta:
        model = Matrix
        fields = ["name"]
        labels = {"name": "Nombre de la matriz"}

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if Matrix.objects.name_taken(self.project, name, exclude=self.instance):
            raise forms.ValidationError("Ya existe una matriz con ese nombre en este proyecto.")
        return name


class SupplySheetForm(forms.Form):
    """The sheet chosen for the supplies import. It must be one of the sheets of the file."""

    supplies_sheet = forms.CharField(error_messages={"required": "Elige la hoja de insumos."})

    def __init__(self, *args, sheets, **kwargs):
        super().__init__(*args, **kwargs)
        self.sheets = sheets

    def clean_supplies_sheet(self):
        value = self.cleaned_data["supplies_sheet"]
        if value not in self.sheets:
            raise forms.ValidationError("La hoja elegida no existe en el archivo.")
        return value


def case_field_form(field, value, instance):
    """A form with ONE editable field of a case, to validate an autosave.

    Returns None when the field is not editable. Only that field is validated, so the other
    fields of the case are never touched.
    """
    if field not in EDITABLE_CASE_FIELDS:
        return None
    form_class = modelform_factory(MatrixCase, fields=[field])
    return form_class({field: value}, instance=instance)


def supply_field_form(field, value, instance):
    """Same as case_field_form, for ONE editable field of a supply."""
    if field not in EDITABLE_SUPPLY_FIELDS:
        return None
    form_class = modelform_factory(MatrixSupply, fields=[field])
    return form_class({field: value}, instance=instance)


def note_field_form(field, value, instance):
    """Same as case_field_form, for ONE editable field of an important note.

    The instance can be a new one (MatrixNote(matrix=matrix)): that is how the first
    keystroke of a new note is validated before the note is created.
    """
    if field not in EDITABLE_NOTE_FIELDS:
        return None
    form_class = modelform_factory(MatrixNote, fields=[field])
    return form_class({field: value}, instance=instance)


def event_field_form(field, value, instance):
    """Same as case_field_form, for ONE editable field of an event of the events log.

    The instance can be a new one (MatrixEvent(matrix=matrix)): that is how the first
    keystroke of a new event is validated before the event is created. The status and the
    start date are required (they cannot be cleared); the end date and the rest can be empty.
    """
    if field not in EDITABLE_EVENT_FIELDS:
        return None
    form_class = modelform_factory(MatrixEvent, fields=[field])
    return form_class({field: value}, instance=instance)


def defect_field_form(field, value, instance):
    """Same as case_field_form, for ONE editable field of a defect.

    The instance can be a new one (MatrixDefect(matrix=matrix)): that is how the first
    keystroke of a new defect is validated before the defect is created. The status and the
    start date are required (they cannot be cleared); the end date, the priority and the rest
    can be empty.
    """
    if field not in EDITABLE_DEFECT_FIELDS:
        return None
    form_class = modelform_factory(MatrixDefect, fields=[field])
    return form_class({field: value}, instance=instance)


def change_request_field_form(field, value, instance):
    """Same as case_field_form, for ONE editable field of a change request.

    The instance can be a new one (MatrixChangeRequest(matrix=matrix)): that is how the first
    keystroke of a new change request is validated before it is created. The status and the
    start date are required (they cannot be cleared); the end date and the rest can be empty.
    """
    if field not in EDITABLE_CHANGE_REQUEST_FIELDS:
        return None
    form_class = modelform_factory(MatrixChangeRequest, fields=[field])
    return form_class({field: value}, instance=instance)


def execution_history_field_form(field, value, instance):
    """Same as case_field_form, for ONE editable field of a record of the execution history.

    The instance can be a new one (MatrixExecutionHistory(matrix=matrix)): that is how the
    first keystroke of a new record is validated before it is created. The date is required
    (it cannot be cleared). The times are written as HH:MM (24 hours) and can be empty.
    """
    if field not in EDITABLE_EXECUTION_HISTORY_FIELDS:
        return None
    form_class = modelform_factory(MatrixExecutionHistory, fields=[field])
    return form_class({field: value}, instance=instance)


def invoice_field_form(field, value, instance):
    """Same as case_field_form, for ONE editable field of an invoice.

    The instance can be a new one (MatrixInvoice(matrix=matrix)): that is how the first
    keystroke of a new invoice is validated before the invoice is created. The test date is
    required (it cannot be cleared); the cutoff date, the region and the rest can be empty. The
    test id is the NO. of a case saved as text, so it is not checked against the cases.
    """
    if field not in EDITABLE_INVOICE_FIELDS:
        return None
    form_class = modelform_factory(MatrixInvoice, fields=[field])
    return form_class({field: value}, instance=instance)