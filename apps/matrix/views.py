from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.imports import temp
from apps.imports.excel import ExcelImportError, detect_sheets, extract_import
from apps.imports.forms import SheetsForm, UploadForm
from apps.imports.supplies import detect_supply_sheets, extract_supplies
from apps.projects.models import Project

from .forms import (
    EDITABLE_SUPPLY_FIELDS,
    MatrixForm,
    SupplySheetForm,
    case_field_form,
    change_request_field_form,
    defect_field_form,
    event_field_form,
    execution_history_field_form,
    invoice_field_form,
    note_field_form,
)
from .managers import clean_text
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
    MatrixSupply,
)

SESSION_PREFIX = "matrix_import"  # one pending Excel per user and matrix
SUPPLIES_SESSION_PREFIX = "matrix_supplies"  # the pending supplies Excel, kept apart


def clean_deep(value):
    """Cleans every text of the import JSON (Excel's "_x000D_" marks become line breaks),
    so the preview and what is saved are both clean."""
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        return [clean_deep(item) for item in value]
    if isinstance(value, dict):
        return {key: clean_deep(item) for key, item in value.items()}
    return value


class MatrixAccessMixin(LoginRequiredMixin):
    """Project resolved from the URL.

    - Project not visible to the user: 404.
    - Writing needs to manage the project (leader or assigned tester) and an active project:
      403 otherwise. Reading only needs to see the project.
    """

    require_manage = True
    project = None
    can_manage = False

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.project = get_object_or_404(
            Project.objects.visible_to(request.user), pk=kwargs["project_id"]
        )
        self.can_manage = (
            self.project.is_active
            and Project.objects.manageable_by(request.user).filter(pk=self.project.pk).exists()
        )
        if self.require_manage and not self.can_manage:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(project=self.project, can_manage=self.can_manage, active_tab="matrix")
        return context

    def list_url(self):
        return reverse("matrix:list", kwargs={"project_id": self.project.pk})

    def detail_url(self):
        return reverse(
            "matrix:detail", kwargs={"project_id": self.project.pk, "pk": self.kwargs["pk"]}
        )

    def supplies_url(self):
        return reverse(
            "matrix:supplies", kwargs={"project_id": self.project.pk, "pk": self.kwargs["pk"]}
        )

    def get_matrix(self, *, active=None):
        queryset = Matrix.objects.of_project(self.project)
        if active is not None:
            queryset = queryset.filter(is_active=active)
        return get_object_or_404(queryset, pk=self.kwargs["pk"])


# --- matrices: list, create, update, archive ----------------------------------
class MatrixListView(MatrixAccessMixin, TemplateView):
    template_name = "matrix/list.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrices = Matrix.objects.of_project(self.project)
        showing_archived = self.request.GET.get("status") == "archived"
        context.update(
            matrices=matrices.archived() if showing_archived else matrices.active(),
            showing_archived=showing_archived,
            active_count=matrices.active().count(),
            archived_count=matrices.archived().count(),
        )
        return context


class MatrixCreateView(MatrixAccessMixin, FormView):
    template_name = "matrix/form.html"
    form_class = MatrixForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["project"] = self.project
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(title="Nueva matriz", submit_label="Crear matriz")
        return context

    def form_valid(self, form):
        matrix = Matrix.objects.create_for(self.project, form.cleaned_data["name"])
        messages.success(self.request, f"Matriz «{matrix.name}» creada.")
        return redirect(self.list_url())


class MatrixUpdateView(MatrixAccessMixin, FormView):
    template_name = "matrix/form.html"
    form_class = MatrixForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs.update(project=self.project, instance=self.get_matrix(active=True))
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(title="Modificar matriz", submit_label="Guardar cambios")
        return context

    def form_valid(self, form):
        matrix = Matrix.objects.rename(self.get_matrix(active=True), form.cleaned_data["name"])
        messages.success(self.request, f"Matriz «{matrix.name}» actualizada.")
        return redirect(self.list_url())


class MatrixArchiveView(MatrixAccessMixin, View):
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        matrix = Matrix.objects.archive(self.get_matrix(active=True))
        messages.success(request, f"Matriz «{matrix.name}» archivada.")
        return redirect(self.list_url())


class MatrixReactivateView(MatrixAccessMixin, View):
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        matrix = Matrix.objects.reactivate(self.get_matrix(active=False))
        messages.success(request, f"Matriz «{matrix.name}» reactivada.")
        return redirect(self.list_url())


# --- matrix detail ("Casos y pasos") ------------------------------------------
class MatrixDetailView(MatrixAccessMixin, TemplateView):
    """Imported matrix: the viewer with cases and steps. Not imported: the import panel (who
    can manage) or a notice (who can only see)."""

    template_name = "matrix/detail.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        viewer_data = MatrixCase.objects.viewer_data(matrix)
        supplies_count = MatrixSupply.objects.of_matrix(matrix).count()
        context.update(
            matrix=matrix,
            matrix_tab="cases",
            imported=bool(viewer_data),
            can_import=self.can_manage and matrix.is_active,
            viewer_data=viewer_data,
            viewer_options={
                "channels": list(MatrixCase.Channel.choices),
                "statuses": list(MatrixCase.Status.choices),
            },
            cases_count=len(viewer_data),
            steps_count=sum(len(case["steps"]) for case in viewer_data),
            supplies_count=supplies_count,
            has_supplies=supplies_count > 0,
        )
        return context


# --- import (JSON endpoints used by static/js/matrix_importer.js) -------------
def fail(message, status=400):
    return JsonResponse({"error": message}, status=status)


class ImportEndpoint(MatrixAccessMixin, View):
    """Only who can manage the project. The matrix must be active."""

    http_method_names = ["post"]

    def session_key(self):
        return f"{SESSION_PREFIX}:{self.kwargs['pk']}"

    def pending(self):
        data = self.request.session.get(self.session_key())
        if not data:
            return None
        try:
            return data if temp.path_of(data["token"]).exists() else None
        except ValueError:
            return None

    def clear_pending(self):
        data = self.request.session.pop(self.session_key(), None)
        if data:
            temp.discard(data.get("token"))

    def run(self, request):
        """Reads the chosen sheets of the pending Excel.

        Returns (data, error response). data is the import JSON already cleaned, and it is
        the single source for both the preview and the save.
        """
        pending = self.pending()
        if not pending:
            return None, fail("Sube primero el archivo Excel.", status=409)
        path = temp.path_of(pending["token"])
        try:
            info = detect_sheets(path)
            form = SheetsForm(request.POST, sheets=info.names)
            if not form.is_valid():
                errors = [error for items in form.errors.values() for error in items]
                return None, fail(" ".join(errors))
            result = extract_import(
                path, form.cleaned_data["matrix_sheet"], form.cleaned_data["steps_sheet"]
            )
        except ExcelImportError as error:
            return None, fail(str(error))
        return clean_deep(result.to_dict()), None


class ImportUploadView(ImportEndpoint):
    def post(self, request, *args, **kwargs):
        self.get_matrix(active=True)
        form = UploadForm(request.POST, request.FILES)
        if not form.is_valid():
            return fail(" ".join(error for items in form.errors.values() for error in items))
        temp.purge_old()
        self.clear_pending()
        uploaded = form.cleaned_data["file"]
        token = temp.save_upload(uploaded)
        try:
            info = detect_sheets(temp.path_of(token))
        except ExcelImportError as error:
            temp.discard(token)
            return fail(str(error))
        request.session[self.session_key()] = {"token": token, "filename": uploaded.name}
        return JsonResponse(
            {
                "filename": uploaded.name,
                "sheets": info.names,
                "matrix": info.matrix,
                "steps": info.steps,
            }
        )


class ImportPreviewView(ImportEndpoint):
    def post(self, request, *args, **kwargs):
        self.get_matrix(active=True)
        data, error = self.run(request)
        if error:
            return error
        return JsonResponse({"data": data})


class ImportSaveView(ImportEndpoint):
    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        already_imported = MatrixCase.objects.of_matrix(matrix).exists()
        if already_imported and request.POST.get("replace") != "1":
            return fail(
                "La matriz ya fue importada. Usa «Reimportar» para reemplazar su contenido.",
                status=409,
            )
        data, error = self.run(request)
        if error:
            return error
        cases, steps = MatrixCase.objects.replace_for(matrix, data)
        self.clear_pending()  # the Excel is deleted: only the data stays
        messages.success(request, f"Importación guardada: {cases} casos y {steps} pasos.")
        return JsonResponse({"redirect": self.detail_url()})


class ImportCancelView(ImportEndpoint):
    def post(self, request, *args, **kwargs):
        self.get_matrix(active=True)
        self.clear_pending()
        return JsonResponse({"ok": True})


# --- autosave of the hand-edited fields of a case -----------------------------
class CaseFieldUpdateView(MatrixAccessMixin, View):
    """Autosave of ONE editable field of a case. Only who can manage the project."""

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        case = get_object_or_404(MatrixCase.objects.of_matrix(matrix), pk=kwargs["case_pk"])
        field = request.POST.get("field", "")
        form = case_field_form(field, request.POST.get("value", ""), case)
        if form is None:
            return fail("Ese campo no se puede modificar.")
        if not form.is_valid():
            return fail(" ".join(form.errors.get(field, [])) or "Valor no válido.")
        MatrixCase.objects.update_fields(case, **form.cleaned_data)
        value = form.cleaned_data[field]
        if hasattr(value, "isoformat"):  # the date
            value = value.isoformat()
        return JsonResponse({"ok": True, "value": value or ""})


# --- supplies page ("Insumos") --------------------------------------------------
class MatrixSuppliesView(MatrixAccessMixin, TemplateView):
    """The supplies of the matrix: import them again or edit them by hand (who can manage),
    or just see them (who can only see the project)."""

    template_name = "matrix/supplies.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        cases = list(MatrixCase.objects.of_matrix(matrix).values("pk", "number", "name"))
        supplies_count = MatrixSupply.objects.of_matrix(matrix).count()
        context.update(
            matrix=matrix,
            matrix_tab="supplies",
            imported=bool(cases),
            can_import=self.can_manage and matrix.is_active,
            supplies_data={
                "groups": MatrixSupply.objects.grouped(matrix),
                "cases": [
                    {"id": case["pk"], "number": case["number"], "name": clean_text(case["name"])}
                    for case in cases
                ],
            },
            supplies_count=supplies_count,
            has_supplies=supplies_count > 0,
        )
        return context


# --- supplies in detail ("Ver a detalle"): its own page, apart from the table ---
class MatrixSuppliesDetailView(MatrixAccessMixin, TemplateView):
    """Every case with its name, scenario and supplies; the cases that share the same supplies
    are grouped by the page's JS. Same permissions as the supplies table: who can see the
    project sees it, and only who can manage it (active project and matrix) edits."""

    template_name = "matrix/supplies_detail.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        cases = list(MatrixCase.objects.of_matrix(matrix).values("pk", "number", "name", "scenario"))
        context.update(
            matrix=matrix,
            matrix_tab="supplies",
            imported=bool(cases),
            can_import=self.can_manage and matrix.is_active,
            detail_data={
                "groups": MatrixSupply.objects.grouped(matrix),
                "cases": [
                    {
                        "id": case["pk"],
                        "number": case["number"],
                        "name": clean_text(case["name"]),
                        "scenario": clean_text(case["scenario"] or ""),
                    }
                    for case in cases
                ],
            },
        )
        return context


# --- important notes ("Notas importantes"): its own page and its autosave endpoints ---
def note_value(value):
    """The value of a note field as JSON (the date goes as AAAA-MM-DD)."""
    return value.isoformat() if hasattr(value, "isoformat") else value


class MatrixNotesView(MatrixAccessMixin, TemplateView):
    """The important notes of the matrix. Who can see the project reads them; only who can
    manage it (active project and matrix) creates and edits them. They do not depend on the
    cases of the matrix."""

    template_name = "matrix/notes.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        context.update(
            matrix=matrix,
            matrix_tab="notes",
            can_edit=self.can_manage and matrix.is_active,
            notes_data={
                "notes": MatrixNote.objects.viewer_data(matrix),
                "today": timezone.localdate().isoformat(),
            },
        )
        return context


class NoteEndpoint(MatrixAccessMixin, View):
    """Autosave of the notes. Only who can manage the project; the matrix must be active."""

    http_method_names = ["post"]

    def read_field(self, request, instance):
        """Validates the ONE field sent. Returns (form, field, error response)."""
        field = request.POST.get("field", "")
        form = note_field_form(field, request.POST.get("value", ""), instance)
        if form is None:
            return None, field, fail("Ese campo no se puede modificar.")
        if not form.is_valid():
            return None, field, fail(" ".join(form.errors.get(field, [])) or "Valor no válido.")
        return form, field, None


class NoteCreateView(NoteEndpoint):
    """Creates the note with the first field the person writes (the date is today's)."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        form, field, error = self.read_field(request, MatrixNote(matrix=matrix))
        if error:
            return error
        note = MatrixNote.objects.create_for(matrix, **form.cleaned_data)
        return JsonResponse(
            {
                "ok": True,
                "id": note.pk,
                "date": note.date.isoformat(),
                "value": note_value(form.cleaned_data[field]),
            }
        )


class NoteUpdateView(NoteEndpoint):
    """Autosave of ONE field of an existing note."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        note = get_object_or_404(MatrixNote.objects.of_matrix(matrix), pk=kwargs["note_pk"])
        form, field, error = self.read_field(request, note)
        if error:
            return error
        MatrixNote.objects.update_fields(note, **form.cleaned_data)
        return JsonResponse({"ok": True, "value": note_value(form.cleaned_data[field])})


# --- events log ("Bitácora de eventos"): its own page and its autosave endpoints ---
def event_value(value):
    """The value of an event field as JSON (the dates go as AAAA-MM-DD, no date as "")."""
    if value is None:
        return ""
    return value.isoformat() if hasattr(value, "isoformat") else value


class MatrixEventsView(MatrixAccessMixin, TemplateView):
    """The events log of the matrix. Who can see the project reads it; only who can manage it
    (active project and matrix) creates and edits the events. It does not depend on the cases
    of the matrix. All the events are shown (no filters)."""

    template_name = "matrix/events.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        context.update(
            matrix=matrix,
            matrix_tab="events",
            can_edit=self.can_manage and matrix.is_active,
            events_data={
                "events": MatrixEvent.objects.viewer_data(matrix),
                "options": {
                    "phases": list(MatrixEvent.Phase.choices),
                    "categories": list(MatrixEvent.Category.choices),
                    "statuses": list(MatrixEvent.Status.choices),
                },
                "defaults": {
                    "category": MatrixEvent.Category.EVENT.value,
                    "status": MatrixEvent.Status.OPEN.value,
                },
            },
        )
        return context


class EventEndpoint(MatrixAccessMixin, View):
    """Autosave of the events. Only who can manage the project; the matrix must be active."""

    http_method_names = ["post"]

    def read_field(self, request, instance):
        """Validates the ONE field sent. Returns (form, field, error response)."""
        field = request.POST.get("field", "")
        form = event_field_form(field, request.POST.get("value", ""), instance)
        if form is None:
            return None, field, fail("Ese campo no se puede modificar.")
        if not form.is_valid():
            return None, field, fail(" ".join(form.errors.get(field, [])) or "Valor no válido.")
        return form, field, None


class EventCreateView(EventEndpoint):
    """Creates the event with the first field the person writes (the start date is today's,
    the status is ABIERTO and the category EVENTO until they change them)."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        form, field, error = self.read_field(request, MatrixEvent(matrix=matrix))
        if error:
            return error
        event = MatrixEvent.objects.create_for(matrix, **form.cleaned_data)
        return JsonResponse(
            {
                "ok": True,
                "id": event.pk,
                "start_date": event.start_date.isoformat(),
                "value": event_value(form.cleaned_data[field]),
            }
        )


class EventUpdateView(EventEndpoint):
    """Autosave of ONE field of an existing event."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        event = get_object_or_404(MatrixEvent.objects.of_matrix(matrix), pk=kwargs["event_pk"])
        form, field, error = self.read_field(request, event)
        if error:
            return error
        MatrixEvent.objects.update_fields(event, **form.cleaned_data)
        return JsonResponse({"ok": True, "value": event_value(form.cleaned_data[field])})


# --- defects ("Defectos"): its own page and its autosave endpoints ---------------
def defect_value(value):
    """The value of a defect field as JSON (the dates go as AAAA-MM-DD, no date as "")."""
    if value is None:
        return ""
    return value.isoformat() if hasattr(value, "isoformat") else value


class MatrixDefectsView(MatrixAccessMixin, TemplateView):
    """The defects of the matrix. Who can see the project reads them; only who can manage it
    (active project and matrix) creates and edits them. They do not depend on the cases of
    the matrix. All the defects are shown (no filters)."""

    template_name = "matrix/defects.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        context.update(
            matrix=matrix,
            matrix_tab="defects",
            can_edit=self.can_manage and matrix.is_active,
            defects_data={
                "defects": MatrixDefect.objects.viewer_data(matrix),
                "options": {
                    "phases": list(MatrixDefect.Phase.choices),
                    "categories": list(MatrixDefect.Category.choices),
                    "statuses": list(MatrixDefect.Status.choices),
                    "priorities": list(MatrixDefect.Priority.choices),
                },
                "defaults": {
                    "category": MatrixDefect.Category.DEFECT.value,
                    "status": MatrixDefect.Status.OPEN.value,
                },
            },
        )
        return context


class DefectEndpoint(MatrixAccessMixin, View):
    """Autosave of the defects. Only who can manage the project; the matrix must be active."""

    http_method_names = ["post"]

    def read_field(self, request, instance):
        """Validates the ONE field sent. Returns (form, field, error response)."""
        field = request.POST.get("field", "")
        form = defect_field_form(field, request.POST.get("value", ""), instance)
        if form is None:
            return None, field, fail("Ese campo no se puede modificar.")
        if not form.is_valid():
            return None, field, fail(" ".join(form.errors.get(field, [])) or "Valor no válido.")
        return form, field, None


class DefectCreateView(DefectEndpoint):
    """Creates the defect with the first field the person writes (the start date is today's,
    the status is ABIERTO and the category DEFECTO until they change them)."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        form, field, error = self.read_field(request, MatrixDefect(matrix=matrix))
        if error:
            return error
        defect = MatrixDefect.objects.create_for(matrix, **form.cleaned_data)
        return JsonResponse(
            {
                "ok": True,
                "id": defect.pk,
                "start_date": defect.start_date.isoformat(),
                "value": defect_value(form.cleaned_data[field]),
            }
        )


class DefectUpdateView(DefectEndpoint):
    """Autosave of ONE field of an existing defect."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        defect = get_object_or_404(MatrixDefect.objects.of_matrix(matrix), pk=kwargs["defect_pk"])
        form, field, error = self.read_field(request, defect)
        if error:
            return error
        MatrixDefect.objects.update_fields(defect, **form.cleaned_data)
        return JsonResponse({"ok": True, "value": defect_value(form.cleaned_data[field])})


# --- change requests ("Change Request"): its own page and its autosave endpoints ---
def change_request_value(value):
    """The value of a change request field as JSON (the dates go as AAAA-MM-DD, no date as "")."""
    if value is None:
        return ""
    return value.isoformat() if hasattr(value, "isoformat") else value


class MatrixChangeRequestsView(MatrixAccessMixin, TemplateView):
    """The change requests of the matrix. Who can see the project reads them; only who can
    manage it (active project and matrix) creates and edits them. They do not depend on the
    cases of the matrix. All of them are shown (no filters)."""

    template_name = "matrix/change_requests.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        context.update(
            matrix=matrix,
            matrix_tab="change_requests",
            can_edit=self.can_manage and matrix.is_active,
            change_requests_data={
                "change_requests": MatrixChangeRequest.objects.viewer_data(matrix),
                "options": {
                    "phases": list(MatrixChangeRequest.Phase.choices),
                    "categories": list(MatrixChangeRequest.Category.choices),
                    "statuses": list(MatrixChangeRequest.Status.choices),
                },
                "defaults": {
                    "category": MatrixChangeRequest.Category.CHANGE_REQUEST.value,
                    "status": MatrixChangeRequest.Status.OPEN.value,
                },
            },
        )
        return context


class ChangeRequestEndpoint(MatrixAccessMixin, View):
    """Autosave of the change requests. Only who can manage the project; the matrix must be
    active."""

    http_method_names = ["post"]

    def read_field(self, request, instance):
        """Validates the ONE field sent. Returns (form, field, error response)."""
        field = request.POST.get("field", "")
        form = change_request_field_form(field, request.POST.get("value", ""), instance)
        if form is None:
            return None, field, fail("Ese campo no se puede modificar.")
        if not form.is_valid():
            return None, field, fail(" ".join(form.errors.get(field, [])) or "Valor no válido.")
        return form, field, None


class ChangeRequestCreateView(ChangeRequestEndpoint):
    """Creates the change request with the first field the person writes (the start date is
    today's, the status is ABIERTO and the category CHANGE REQUEST until they change them)."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        form, field, error = self.read_field(request, MatrixChangeRequest(matrix=matrix))
        if error:
            return error
        change = MatrixChangeRequest.objects.create_for(matrix, **form.cleaned_data)
        return JsonResponse(
            {
                "ok": True,
                "id": change.pk,
                "start_date": change.start_date.isoformat(),
                "value": change_request_value(form.cleaned_data[field]),
            }
        )


class ChangeRequestUpdateView(ChangeRequestEndpoint):
    """Autosave of ONE field of an existing change request."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        change = get_object_or_404(
            MatrixChangeRequest.objects.of_matrix(matrix), pk=kwargs["change_pk"]
        )
        form, field, error = self.read_field(request, change)
        if error:
            return error
        MatrixChangeRequest.objects.update_fields(change, **form.cleaned_data)
        return JsonResponse({"ok": True, "value": change_request_value(form.cleaned_data[field])})


# --- execution history ("Historial de ejecución"): its own page and its autosave endpoints ---
def execution_history_value(value):
    """The value of a record field as JSON: the date as AAAA-MM-DD, a time as HH:MM (24
    hours), and no value as ""."""
    if value is None:
        return ""
    if hasattr(value, "hour"):  # a time
        return value.strftime("%H:%M")
    return value.isoformat() if hasattr(value, "isoformat") else value


class MatrixExecutionHistoryView(MatrixAccessMixin, TemplateView):
    """The test execution history of the matrix. Who can see the project reads it; only who
    can manage it (active project and matrix) creates and edits the records. It does not depend
    on the cases of the matrix. All the records are shown (no filters); the total of each one
    is worked out by the page from its two times.

    Each record also has its "cases passed": the cases (by NO.) that were passed in that
    execution. The selector offers the cases with the PASSED status; the page hides the ones
    already chosen in another record (and the server checks it again)."""

    template_name = "matrix/execution_history.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        passed_cases = (
            MatrixCase.objects.of_matrix(matrix)
            .filter(status=MatrixCase.Status.PASSED)
            .exclude(number="")
            .order_by("position")
            .values("number", "name")
        )
        context.update(
            matrix=matrix,
            matrix_tab="execution_history",
            can_edit=self.can_manage and matrix.is_active,
            execution_history_data={
                "records": MatrixExecutionHistory.objects.viewer_data(matrix),
                "options": {
                    "cases": [
                        {"number": case["number"], "name": clean_text(case["name"])}
                        for case in passed_cases
                    ],
                },
            },
        )
        return context


class ExecutionHistoryEndpoint(MatrixAccessMixin, View):
    """Autosave of the execution history. Only who can manage the project; the matrix must be
    active."""

    http_method_names = ["post"]

    def read_field(self, request, instance):
        """Validates the ONE field sent. Returns (form, field, error response)."""
        field = request.POST.get("field", "")
        form = execution_history_field_form(field, request.POST.get("value", ""), instance)
        if form is None:
            return None, field, fail("Ese campo no se puede modificar.")
        if not form.is_valid():
            return None, field, fail(" ".join(form.errors.get(field, [])) or "Valor no válido.")
        return form, field, None


class ExecutionHistoryCreateView(ExecutionHistoryEndpoint):
    """Creates the record with the first field the person writes (the date is today's until
    they change it)."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        form, field, error = self.read_field(request, MatrixExecutionHistory(matrix=matrix))
        if error:
            return error
        record = MatrixExecutionHistory.objects.create_for(matrix, **form.cleaned_data)
        return JsonResponse(
            {
                "ok": True,
                "id": record.pk,
                "date": record.date.isoformat(),
                "value": execution_history_value(form.cleaned_data[field]),
            }
        )


class ExecutionHistoryUpdateView(ExecutionHistoryEndpoint):
    """Autosave of ONE field of an existing record."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        record = get_object_or_404(
            MatrixExecutionHistory.objects.of_matrix(matrix), pk=kwargs["record_pk"]
        )
        form, field, error = self.read_field(request, record)
        if error:
            return error
        MatrixExecutionHistory.objects.update_fields(record, **form.cleaned_data)
        return JsonResponse(
            {"ok": True, "value": execution_history_value(form.cleaned_data[field])}
        )


class ExecutionHistoryPassedAddView(ExecutionHistoryEndpoint):
    """Chooses a passed case (sent as "number") in a record. The case must have the PASSED
    status, and it can only be in one record of the matrix."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        record = get_object_or_404(
            MatrixExecutionHistory.objects.of_matrix(matrix), pk=kwargs["record_pk"]
        )
        number = (request.POST.get("number") or "").strip()
        is_passed = bool(number) and (
            MatrixCase.objects.of_matrix(matrix)
            .filter(number=number, status=MatrixCase.Status.PASSED)
            .exists()
        )
        if not is_passed:
            return fail("Ese caso no está en estatus Pasado.")
        if not MatrixExecutionPassedCase.objects.assign(record, number):
            return fail("Ese caso ya está en otro registro del historial.", status=409)
        return JsonResponse({"ok": True})


class ExecutionHistoryPassedRemoveView(ExecutionHistoryEndpoint):
    """Takes a case out of a record (sent as "number"), so it can be chosen again."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        record = get_object_or_404(
            MatrixExecutionHistory.objects.of_matrix(matrix), pk=kwargs["record_pk"]
        )
        number = (request.POST.get("number") or "").strip()
        MatrixExecutionPassedCase.objects.unassign(record, number)
        return JsonResponse({"ok": True})


# --- invoices ("Facturas"): its own page and its autosave endpoints ---------------
def invoice_value(value):
    """The value of an invoice field as JSON (the dates go as AAAA-MM-DD, no date as "")."""
    if value is None:
        return ""
    return value.isoformat() if hasattr(value, "isoformat") else value


class MatrixInvoicesView(MatrixAccessMixin, TemplateView):
    """The invoices of the matrix. Who can see the project reads them; only who can manage it
    (active project and matrix) creates and edits them. They do not depend on the cases of the
    matrix: "ID prueba" is the NO. of a case saved as text, so importing the cases again keeps
    the invoices. All of them are shown (no filters)."""

    template_name = "matrix/invoices.html"
    require_manage = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        matrix = self.get_matrix()
        cases = MatrixCase.objects.of_matrix(matrix).values("number", "name")
        context.update(
            matrix=matrix,
            matrix_tab="invoices",
            can_edit=self.can_manage and matrix.is_active,
            invoices_data={
                "invoices": MatrixInvoice.objects.viewer_data(matrix),
                "options": {
                    "regions": list(MatrixInvoice.Region.choices),
                    # the cases the "ID prueba" list offers
                    "cases": [
                        {"number": case["number"], "name": clean_text(case["name"])}
                        for case in cases
                        if case["number"]
                    ],
                },
            },
        )
        return context


class InvoiceEndpoint(MatrixAccessMixin, View):
    """Autosave of the invoices. Only who can manage the project; the matrix must be active."""

    http_method_names = ["post"]

    def read_field(self, request, instance):
        """Validates the ONE field sent. Returns (form, field, error response)."""
        field = request.POST.get("field", "")
        form = invoice_field_form(field, request.POST.get("value", ""), instance)
        if form is None:
            return None, field, fail("Ese campo no se puede modificar.")
        if not form.is_valid():
            return None, field, fail(" ".join(form.errors.get(field, [])) or "Valor no válido.")
        return form, field, None


class InvoiceCreateView(InvoiceEndpoint):
    """Creates the invoice with the first field the person writes (the test date is today's
    until they change it)."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        form, field, error = self.read_field(request, MatrixInvoice(matrix=matrix))
        if error:
            return error
        invoice = MatrixInvoice.objects.create_for(matrix, **form.cleaned_data)
        return JsonResponse(
            {
                "ok": True,
                "id": invoice.pk,
                "test_date": invoice.test_date.isoformat(),
                "value": invoice_value(form.cleaned_data[field]),
            }
        )


class InvoiceUpdateView(InvoiceEndpoint):
    """Autosave of ONE field of an existing invoice."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        invoice = get_object_or_404(
            MatrixInvoice.objects.of_matrix(matrix), pk=kwargs["invoice_pk"]
        )
        form, field, error = self.read_field(request, invoice)
        if error:
            return error
        MatrixInvoice.objects.update_fields(invoice, **form.cleaned_data)
        return JsonResponse({"ok": True, "value": invoice_value(form.cleaned_data[field])})


# --- supplies import (JSON endpoints, same rules as the cases import) ---------
class SuppliesEndpoint(ImportEndpoint):
    """Only who can manage the project. The matrix must be active and have cases."""

    def session_key(self):
        return f"{SUPPLIES_SESSION_PREFIX}:{self.kwargs['pk']}"

    def check_cases(self, matrix):
        if not MatrixCase.objects.of_matrix(matrix).exists():
            return fail("Primero importa los casos de la matriz.", status=409)
        return None

    def read(self, request, matrix):
        """Reads the chosen sheet of the pending Excel and links it with the cases.
        Returns ({"data", "link"}, error response)."""
        pending = self.pending()
        if not pending:
            return None, fail("Sube primero el archivo Excel.", status=409)
        path = temp.path_of(pending["token"])
        try:
            info = detect_supply_sheets(path)
            form = SupplySheetForm(request.POST, sheets=info.names)
            if not form.is_valid():
                errors = [error for items in form.errors.values() for error in items]
                return None, fail(" ".join(errors))
            data = extract_supplies(path, form.cleaned_data["supplies_sheet"]).to_dict()
        except ExcelImportError as error:
            return None, fail(str(error))
        return {"data": data, "link": MatrixSupply.objects.link(matrix, data)}, None


class SuppliesUploadView(SuppliesEndpoint):
    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        error = self.check_cases(matrix)
        if error:
            return error
        form = UploadForm(request.POST, request.FILES)
        if not form.is_valid():
            return fail(" ".join(error for items in form.errors.values() for error in items))
        temp.purge_old()
        self.clear_pending()
        uploaded = form.cleaned_data["file"]
        token = temp.save_upload(uploaded)
        try:
            info = detect_supply_sheets(temp.path_of(token))
        except ExcelImportError as error:
            temp.discard(token)
            return fail(str(error))
        request.session[self.session_key()] = {"token": token, "filename": uploaded.name}
        return JsonResponse({"filename": uploaded.name, "sheets": info.names, "supplies": info.supplies})


class SuppliesPreviewView(SuppliesEndpoint):
    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        error = self.check_cases(matrix)
        if error:
            return error
        payload, error = self.read(request, matrix)
        if error:
            return error
        return JsonResponse(payload)


class SuppliesSaveView(SuppliesEndpoint):
    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        error = self.check_cases(matrix)
        if error:
            return error
        if MatrixSupply.objects.of_matrix(matrix).exists() and request.POST.get("replace") != "1":
            return fail(
                "La matriz ya tiene insumos. Usa «Reimportar» para reemplazarlos.", status=409
            )
        payload, error = self.read(request, matrix)
        if error:
            return error
        if not payload["link"]["items"]:
            return fail("Ningún insumo coincide con los casos de la matriz. Revisa los IDs.")
        count = MatrixSupply.objects.replace_for(matrix, payload["link"])
        self.clear_pending()  # the Excel is deleted: only the data stays
        messages.success(request, f"Insumos guardados: {count}.")
        return JsonResponse({"redirect": self.supplies_url()})


class SuppliesCancelView(SuppliesEndpoint):
    def post(self, request, *args, **kwargs):
        self.get_matrix(active=True)
        self.clear_pending()
        return JsonResponse({"ok": True})


# --- supplies: edit by hand (a supply = one record, shared by all its cases) --
def parse_ids(request):
    """The ids of the rows of one supply, sent as "1,2,3"."""
    try:
        return [int(item) for item in request.POST.get("ids", "").split(",") if item.strip()]
    except ValueError:
        return []


class SupplyEndpoint(MatrixAccessMixin, View):
    """Only who can manage the project. The matrix must be active."""

    http_method_names = ["post"]


class SupplyGroupUpdateView(SupplyEndpoint):
    """Autosave of ONE field of a supply: it is saved in all the cases it belongs to."""

    def post(self, request, *args, **kwargs):
        matrix = self.get_matrix(active=True)
        field = request.POST.get("field", "")
        ids = parse_ids(request)
        if field not in EDITABLE_SUPPLY_FIELDS or not ids:
            return fail("Datos inválidos.")
        value = (clean_text(request.POST.get("value", "")) or "").strip()
        max_length = MatrixSupply._meta.get_field(field).max_length
        if len(value) > max_length:
            return fail(f"Máximo {max_length} caracteres.")
        updated = MatrixSupply.objects.update_group(matrix, ids, field, value)
        return JsonResponse({"ok": True, "updated": updated})