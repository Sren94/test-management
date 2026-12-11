from django.http import JsonResponse
from django.views import View

from apps.matrix.views import MatrixAccessMixin

from .forms import titles_field_form
from .managers import TITLE_FIELDS
from .models import ExportTitles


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