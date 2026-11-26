from django import forms

from .models import Matrix


class MatrixForm(forms.ModelForm):
    class Meta:
        model = Matrix
        fields = ["name"]
        labels = {"name": "Nombre de la matriz"}

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if Matrix.objects.name_taken(self.project, name, exclude=self.instance):
            raise forms.ValidationError("Ya existe una matriz con ese nombre en este proyecto.")
        return name