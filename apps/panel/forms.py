from django import forms

from apps.accounts.models import User
from apps.teams.models import Membership, Role, Team


class UserCreateForm(forms.ModelForm):
    is_admin = forms.BooleanField(
        label="Es administrador",
        required=False,
        help_text=(
            "Los administradores gestionan todo el sistema; no pertenecen a equipos ni crean "
            "proyectos. Se les genera una contraseña temporal. Los demás usuarios empiezan "
            "con su nombre de usuario como contraseña."
        ),
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email")
        labels = {
            "username": "Usuario",
            "first_name": "Nombre",
            "last_name": "Apellidos",
            "email": "Correo",
        }

    def clean_email(self):
        return self.cleaned_data["email"].lower()

    def save(self, commit=True):
        """Creates the user through the manager.

        Returns (user, temp_password). temp_password is None for regular users, whose
        initial password is their username; admins get a random temporary one.
        """
        data = self.cleaned_data
        common = {
            "username": data["username"],
            "email": data["email"],
            "first_name": data["first_name"],
            "last_name": data["last_name"],
        }
        if data.get("is_admin"):
            return User.objects.create_admin(**common)
        return User.objects.create_user(**common), None


class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")
        labels = {
            "first_name": "Nombre",
            "last_name": "Apellidos",
            "email": "Correo",
        }

    def clean_email(self):
        return self.cleaned_data["email"].lower()


class TeamForm(forms.ModelForm):
    """Create and edit a team. Members and roles are handled separately."""

    class Meta:
        model = Team
        fields = ("name",)
        labels = {"name": "Nombre del equipo"}

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())  # trims and collapses spaces
        if Team.objects.name_exists(name, exclude_pk=self.instance.pk):
            raise forms.ValidationError("Ya existe un equipo con ese nombre.")
        return name
class RoleChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, role):
        return role.label


class MembershipAddForm(forms.Form):
    """Adds a person to ONE team, choosing the role they will have there."""

    user = forms.ModelChoiceField(label="Persona", queryset=User.objects.none())
    role = RoleChoiceField(label="Cargo en este equipo", queryset=Role.objects.all())

    def __init__(self, *args, team, **kwargs):
        super().__init__(*args, **kwargs)
        self.team = team
        users = User.objects.assignable_to(team).order_by("first_name", "last_name")
        self.fields["user"].queryset = users
        self.fields["user"].label_from_instance = lambda u: f"{u.get_full_name()} ({u.username})"

    def save(self):
        data = self.cleaned_data
        return Membership.objects.assign(user=data["user"], team=self.team, role=data["role"])


class MembershipRoleForm(forms.Form):
    """Changes the role of one membership."""

    role = RoleChoiceField(queryset=Role.objects.all())
class MembershipMoveForm(forms.Form):
    """Picks the destination team and the role the person will have there."""

    team = forms.ModelChoiceField(
        label="Equipo destino",
        queryset=Team.objects.none(),
        empty_label="Selecciona un equipo",
    )
    role = RoleChoiceField(label="Cargo en el equipo destino", queryset=Role.objects.all())

    def __init__(self, *args, membership, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["team"].queryset = Team.objects.available_for(membership.user).order_by("name")
        self.fields["role"].initial = membership.role  # keeps the same role by default