from django.urls import path

from . import views

app_name = "exports"

urlpatterns = [
    path(
        "matrices/<int:pk>/titles/",
        views.TitlesView.as_view(),
        name="titles",
    ),
    path(
        "matrices/<int:pk>/titles/update/",
        views.TitleUpdateView.as_view(),
        name="title_update",
    ),
    path(
        "matrices/<int:pk>/download/",
        views.DownloadExcelView.as_view(),
        name="download",
    ),
]