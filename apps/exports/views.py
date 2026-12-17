import re
import tempfile
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.utils.http import content_disposition_header
from django.views import View

from apps.matrix.models import MatrixStep
from apps.matrix.views import MatrixAccessMixin

from .forms import titles_field_form
from .managers import TITLE_FIELDS
from .matrix_report import ReportBlocked, channel_groups, write_report
from .models import ExportTitles
from .xlsx_writer import TemplateError

TEMPLATE_NAME = "Plantilla.xlsx"  # lives in MEDIA_ROOT; it is only read, never modified
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FILENAME_PREFIX = "Reporte_De_Ejecucion"
TEXT_CONTENT_TYPE = "text/plain; charset=utf-8"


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
    """Current titles of the matrix (read: only needs to see the project)."""

    require_manage = False

    def get(self, request, *args, **kwargs):
        matrix = self.get_matrix()
        return JsonResponse(
            {
                "titles": ExportTitles.objects.viewer_data(matrix),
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