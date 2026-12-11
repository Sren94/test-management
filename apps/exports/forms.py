from django.forms import modelform_factory

from .managers import TITLE_FIELDS
from .models import ExportTitles


def titles_field_form(field):
    """Form class that validates a single title field (used by autosave)."""
    if field not in TITLE_FIELDS:
        raise ValueError(f"Field not editable: {field}")
    return modelform_factory(ExportTitles, fields=[field])