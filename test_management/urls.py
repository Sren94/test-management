from django.contrib import admin
from django.urls import include, path

from apps.projects.views import HomeView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("panel/", include("apps.panel.urls")),
    path("projects/", include("apps.projects.urls")),
    path("", HomeView.as_view(), name="home"),
    path("projects/<int:project_id>/imports/", include("apps.imports.urls")),
    path("projects/<int:project_id>/matrix/", include("apps.matrix.urls")),
    path("projects/<int:project_id>/test-matrices/", include("apps.imports.urls")),
]