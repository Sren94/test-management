from django.conf import settings
from django.conf.urls.static import static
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
    path("projects/<int:project_id>/exports/", include("apps.exports.urls")),
    path("projects/<int:project_id>/test-matrices/", include("apps.imports.urls")),
]

# Uploaded files (MEDIA) are served by Django only while developing. In production the web
# server serves them (or, better, a view with permissions), so this never runs there.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)