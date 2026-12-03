import json

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import FormView, TemplateView

from apps.projects.models import Project

from . import temp
from .excel import ExcelImportError, detect_sheets, extract_import
from .forms import SheetsForm, UploadForm

SESSION_UPLOAD = "matrix_upload"  # {"project", "token", "filename"}
SESSION_RESULT = "matrix_result"  # {"project", "data"}  <- the JSON variable


class ProjectMatrixMixin(LoginRequiredMixin):
    """Only who can manage the project gets in (403). A project that is not visible is a 404."""

    project = None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.project = get_object_or_404(
            Project.objects.visible_to(request.user), pk=kwargs["project_id"]
        )
        if not Project.objects.manageable_by(request.user).filter(pk=self.project.pk).exists():
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["project"] = self.project
        return context

    def pending_upload(self):
        data = self.request.session.get(SESSION_UPLOAD)
        if not data or data.get("project") != self.project.pk:
            return None
        try:
            if not temp.path_of(data["token"]).exists():
                return None
        except ValueError:
            return None
        return data

    def clear_upload(self):
        data = self.request.session.pop(SESSION_UPLOAD, None)
        if data:
            temp.discard(data.get("token"))


class UploadView(ProjectMatrixMixin, FormView):
    template_name = "imports/upload.html"
    form_class = UploadForm

    def form_valid(self, form):
        temp.purge_old()
        self.clear_upload()
        uploaded = form.cleaned_data["file"]
        token = temp.save_upload(uploaded)
        try:
            detect_sheets(temp.path_of(token))  # fails now if the file is not a valid xlsx
        except ExcelImportError as error:
            temp.discard(token)
            form.add_error("file", str(error))
            return self.form_invalid(form)
        self.request.session[SESSION_UPLOAD] = {
            "project": self.project.pk,
            "token": token,
            "filename": uploaded.name,
        }
        return redirect("imports:sheets", project_id=self.project.pk)


class SheetsView(ProjectMatrixMixin, FormView):
    template_name = "imports/sheets.html"
    form_class = SheetsForm

    def load_upload(self):
        """Loads the pending file. Returns a redirect when there is nothing to work with."""
        data = self.pending_upload()
        if not data:
            return redirect("imports:upload", project_id=self.project.pk)
        self.filename = data["filename"]
        self.path = temp.path_of(data["token"])
        try:
            self.info = detect_sheets(self.path)
        except ExcelImportError as error:
            self.clear_upload()
            messages.error(self.request, str(error))
            return redirect("imports:upload", project_id=self.project.pk)
        return None

    def get(self, request, *args, **kwargs):
        return self.load_upload() or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self.load_upload() or super().post(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["sheets"] = self.info.names
        return kwargs

    def get_initial(self):
        return {"matrix_sheet": self.info.matrix or "", "steps_sheet": self.info.steps or ""}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filename"] = self.filename
        context["info"] = self.info
        return context

    def form_valid(self, form):
        try:
            result = extract_import(
                self.path, form.cleaned_data["matrix_sheet"], form.cleaned_data["steps_sheet"]
            )
        except ExcelImportError as error:
            form.add_error(None, str(error))
            return self.form_invalid(form)
        # The JSON variable: lives in the user's session, the Excel itself is deleted.
        self.request.session[SESSION_RESULT] = {
            "project": self.project.pk,
            "data": result.to_dict(),
        }
        self.clear_upload()
        return redirect("imports:result", project_id=self.project.pk)


class ResultView(ProjectMatrixMixin, TemplateView):
    template_name = "imports/result.html"

    def get(self, request, *args, **kwargs):
        stored = request.session.get(SESSION_RESULT)
        if not stored or stored.get("project") != self.project.pk:
            return redirect("imports:upload", project_id=self.project.pk)
        data = stored["data"]
        context = self.get_context_data(
            data=data, data_json=json.dumps(data, ensure_ascii=False, indent=2)
        )
        return self.render_to_response(context)