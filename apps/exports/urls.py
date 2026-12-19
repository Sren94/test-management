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
        "matrices/<int:pk>/status/update/",
        views.GeneralStatusUpdateView.as_view(),
        name="status_update",
    ),
    path(
        "matrices/<int:pk>/legacy/<slug:table>/<int:slot>/update/",
        views.LegacyUpdateView.as_view(),
        name="legacy_update",
    ),
    path(
        "matrices/<int:pk>/check/",
        views.CheckExcelView.as_view(),
        name="check",
    ),
    path(
        "matrices/<int:pk>/download/",
        views.DownloadExcelView.as_view(),
        name="download",
    ),
]