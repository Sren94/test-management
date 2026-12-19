import re
import tempfile
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError
from django.http import Http404, HttpResponse, JsonResponse
from django.utils.http import content_disposition_header
from django.views import View

from apps.matrix.models import MatrixStep
from apps.matrix.views import MatrixAccessMixin

from .forms import general_status_form, legacy_row_form, titles_field_form
from .managers import DEFAULT_LEGACIES, LEGACY_SLOTS, TITLE_FIELDS, normalize_legacy_value
from .matrix_report import ReportBlocked, channel_groups, write_report
from .models import ExportDefectsByLegacy, ExportEventsByLegacy, ExportGeneralStatus, ExportTitles
from .xlsx_writer import TemplateError

TEMPLATE_NAME = "Plantilla.xlsx"  # lives in MEDIA_ROOT; it is only read, never modified
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FILENAME_PREFIX = "Reporte_De_Ejecucion"
TEXT_CONTENT_TYPE = "text/plain; charset=utf-8"

# the two "by legacy" tables of the modal, by the name used in the URL
LEGACY_TABLES = {"events": ExportEventsByLegacy, "defects": ExportDefectsByLegacy}


def safe_filename_part(text: str) -> str:
    """Keep letters, digits, "-" and "_"; any other run of characters becomes one "_"."""
    return re.sub(r"[^\w-]+", "_", text.strip(), flags=re.ASCII).strip("_")


def sisap_folio(matrix) -> str:
    """First SISAP folio found in the steps of the matrix (it repeats in every step)."""
    folio = (
        MatrixStep.objects.filter(case__matrix=matrix)
        .exclude(sisap_folio="")
        .order_by("case__position", "position")
        .values_list("sisap_folio", flat=True)
        .first()
    )
    return safe_filename_part(folio.splitlines()[0]) if folio else ""


class TitlesView(MatrixAccessMixin, View):
    """What the modal shows: the titles, the general status and the two "by legacy" tables
    (read: only needs to see the project)."""

    require_manage = False

    def get(self, request, *args, **kwargs):
        matrix = self.get_matrix()
        return JsonResponse(
            {
                "titles": ExportTitles.objects.viewer_data(matrix),
                "general_status": ExportGeneralStatus.objects.viewer_data(matrix),
                "general_status_options": [
                    {"value": value, "label": label} for value, label in ExportGeneralStatus.Status.choices
                ],
                "events_by_legacy": ExportEventsByLegacy.objects.viewer_data(matrix),
                "defects_by_legacy": ExportDefectsByLegacy.objects.viewer_data(matrix),
                "legacy_options": [DEFAULT_LEGACIES[slot] for slot in LEGACY_SLOTS],
                "can_edit": self.can_manage and matrix.is_active,
            }
        )


class TitleUpdateView(MatrixAccessMixin, View):
    """Autosave of one title field (needs manage permission and an active matrix)."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)

        field = request.POST.get("field", "")
        if field not in TITLE_FIELDS:
            return JsonResponse({"error": "Campo no válido."}, status=400)

        form = titles_field_form(field)(data={field: request.POST.get("value", "")})
        if not form.is_valid():
            message = " ".join(form.errors.get(field, ["Valor no válido."]))
            return JsonResponse({"error": message}, status=400)

        ExportTitles.objects.update_field(matrix, field, form.cleaned_data[field])
        return JsonResponse({"ok": True})


class GeneralStatusUpdateView(MatrixAccessMixin, View):
    """Autosave of the general status (needs manage permission and an active matrix)."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)

        form = general_status_form(request.POST.get("value", ""))
        if not form.is_valid():
            return JsonResponse({"error": "Estatus no válido."}, status=400)

        value = form.cleaned_data["status"]
        ExportGeneralStatus.objects.update_status(matrix, value)
        return JsonResponse({"ok": True, "value": value})


class LegacyUpdateView(MatrixAccessMixin, View):
    """Autosave of ONE field of a row of a "by legacy" table (needs manage permission and an
    active matrix). The row is created with the first edit."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)

        model = LEGACY_TABLES.get(kwargs["table"])
        slot = kwargs["slot"]
        if model is None or slot not in LEGACY_SLOTS:
            raise Http404

        field = request.POST.get("field", "")
        if field not in model.EDITABLE_FIELDS:
            return JsonResponse({"error": "Campo no válido."}, status=400)

        default = "" if field == "legacy" else str(model._meta.get_field(field).get_default())
        value = normalize_legacy_value(field, request.POST.get("value", ""), default)

        row = model.objects.of_matrix(matrix).filter(slot=slot).first()
        if row is None:
            row = model(matrix=matrix, slot=slot, legacy=DEFAULT_LEGACIES[slot])

        form = legacy_row_form(model, field, value, row)
        if not form.is_valid():
            message = " ".join(form.errors.get(field, ["Valor no válido."]))
            return JsonResponse({"error": message}, status=400)
        value = form.cleaned_data[field]

        if field == "legacy" and model.objects.legacy_taken(matrix, slot, value):
            return JsonResponse({"error": "Ese legado ya está en la tabla."}, status=400)

        try:
            model.objects.update_field(matrix, slot, field, value)
        except IntegrityError:
            return JsonResponse({"error": "Ese legado ya está en la tabla."}, status=400)
        return JsonResponse({"ok": True, "value": value})


class CheckExcelView(MatrixAccessMixin, View):
    """Tells the page if the report can be made, BEFORE the download starts. When it cannot,
    the message is shown to the person in a pop-up."""

    require_manage = False  # exporting only needs to see the project

    def get(self, request, *args, **kwargs):
        matrix = self.get_matrix()
        try:
            channel_groups(matrix)
        except ReportBlocked as error:
            return JsonResponse({"ok": False, "message": str(error)})
        return JsonResponse({"ok": True})


class DownloadExcelView(MatrixAccessMixin, View):
    """Copy of the template filled with the matrix data; downloaded, never stored."""

    require_manage = False  # exporting only needs to see the project

    def get(self, request, *args, **kwargs):
        matrix = self.get_matrix()
        template = Path(settings.MEDIA_ROOT) / TEMPLATE_NAME

        suffix = sisap_folio(matrix) or safe_filename_part(matrix.name) or "matriz"
        filename = f"{FILENAME_PREFIX}_{suffix}.xlsx"

        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / filename
            try:
                write_report(matrix, template, output)
            except ReportBlocked as error:
                # the page checks this before downloading; this is only for a direct visit
                return HttpResponse(str(error), status=409, content_type=TEXT_CONTENT_TYPE)
            except TemplateError as error:
                return HttpResponse(
                    f"No se pudo generar el Excel: {error}",
                    status=500,
                    content_type=TEXT_CONTENT_TYPE,
                )
            content = output.read_bytes()

        response = HttpResponse(content, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = content_disposition_header(True, filename)
        return response