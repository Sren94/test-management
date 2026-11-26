from django import forms

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


class UploadForm(forms.Form):
    file = forms.FileField(label="Archivo Excel (.xlsx)")

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        if not uploaded.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("El archivo debe ser un .xlsx.")
        if uploaded.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("El archivo supera los 10 MB.")
        return uploaded


class SheetsForm(forms.Form):
    matrix_sheet = forms.ChoiceField(label="Hoja de la matriz de pruebas")
    steps_sheet = forms.ChoiceField(label="Hoja de pasos")

    def __init__(self, *args, sheets, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [("", "— Elige una hoja —")] + [(name, name) for name in sheets]
        self.fields["matrix_sheet"].choices = choices
        self.fields["steps_sheet"].choices = choices

    def clean(self):
        data = super().clean()
        if data.get("matrix_sheet") and data.get("matrix_sheet") == data.get("steps_sheet"):
            raise forms.ValidationError("Elige dos hojas distintas.")
        return data