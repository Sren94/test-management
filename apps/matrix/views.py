from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.projects.models import Project

from .forms import MatrixForm
from .models import Matrix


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

    def get_matrix(self, *, active=None):
        queryset = Matrix.objects.of_project(self.project)
        if active is not None:
            queryset = queryset.filter(is_active=active)
        return get_object_or_404(queryset, pk=self.kwargs["pk"])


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