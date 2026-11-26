from django.urls import path

from . import views

app_name = "imports"

urlpatterns = [
    path("", views.UploadView.as_view(), name="upload"),
    path("hojas/", views.SheetsView.as_view(), name="sheets"),
    path("resultado/", views.ResultView.as_view(), name="result"),
]