from django import forms

from apps.accounts.models import User
from apps.teams.models import Team

from .models import Project, ProjectAssignment

OPTIONAL_LABELS = {
    "test_ticket": "Ticket de pruebas",
    "supplies_folio": "Folio de insumos",
}


class ProjectCreateForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ("name", "sisap_folio", "test_ticket", "supplies_folio", "team")
        labels = {
            "name": "Nombre",
            "sisap_folio": "Folio SISAP",
            "team": "Equipo",
            **OPTIONAL_LABELS,
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        teams = Team.objects.of_member(user).order_by("name")
        self.fields["team"].queryset = teams  # only the user's own teams
        self.fields["team"].empty_label = "Selecciona un equipo"
        if teams.count() == 1:
            self.fields["team"].initial = teams.first()

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def save(self, commit=True):
        """Creates the project through the manager (the creator is assigned)."""
        data = self.cleaned_data
        return Project.objects.create_with_creator(
            name=data["name"],
            sisap_folio=data["sisap_folio"],
            test_ticket=data["test_ticket"],
            supplies_folio=data["supplies_folio"],
            team=data["team"],
            created_by=self.user,
        )


class ProjectUpdateForm(forms.ModelForm):
    """The team is not editable: a project stays in the team that created it."""

    class Meta:
        model = Project
        fields = ("name", "sisap_folio", "test_ticket", "supplies_folio")
        labels = {"name": "Nombre", "sisap_folio": "Folio SISAP", **OPTIONAL_LABELS}

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())


class ProjectAssignForm(forms.Form):
    """Picks a person of the project's team who is not assigned yet, and why."""

    user = forms.ModelChoiceField(
        label="Persona",
        queryset=User.objects.none(),
        empty_label="Selecciona una persona",
        error_messages={
            "required": "Elige a una persona del equipo.",
            "invalid_choice": "Elige a una persona del equipo que aún no esté asignada.",
        },
    )
    reason = forms.CharField(
        label="Motivo",
        max_length=250,
        widget=forms.TextInput(
            attrs={"maxlength": 250, "placeholder": "¿Por qué se asigna a esta persona?"}
        ),
        error_messages={
            "required": "Escribe el motivo de la asignación.",
            "max_length": "El motivo puede tener máximo 250 caracteres.",
        },
    )

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = ProjectAssignment.objects.candidates(project)
        self.fields["user"].label_from_instance = lambda u: f"{u.get_full_name()} ({u.username})"

    def clean_reason(self):
        return " ".join(self.cleaned_data["reason"].split())