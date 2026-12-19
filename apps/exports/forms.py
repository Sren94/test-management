from django.forms import modelform_factory

from .managers import TITLE_FIELDS
from .models import ExportGeneralStatus, ExportTitles


def titles_field_form(field):
    """Form class that validates a single title field (used by autosave)."""
    if field not in TITLE_FIELDS:
        raise ValueError(f"Field not editable: {field}")
    return modelform_factory(ExportTitles, fields=[field])


def general_status_form(value):
    """A form that validates the general status (it must be one of the choices)."""
    return modelform_factory(ExportGeneralStatus, fields=["status"])({"status": value})


def legacy_row_form(model, field, value, instance):
    """A form with ONE field of a "by legacy" row, to validate an autosave.

    Returns None when the field is not editable. The instance can be a new row
    (model(matrix=matrix, slot=slot)): that is how the first edit is validated before the row
    is created. Only that field is validated.
    """
    if field not in model.EDITABLE_FIELDS:
        return None
    form_class = modelform_factory(model, fields=[field])
    return form_class({field: value}, instance=instance)