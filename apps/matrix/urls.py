from django.urls import path

from . import views

app_name = "matrix"

urlpatterns = [
    path("", views.MatrixListView.as_view(), name="list"),
    path("new/", views.MatrixCreateView.as_view(), name="create"),
    path("<int:pk>/edit/", views.MatrixUpdateView.as_view(), name="update"),
    path("<int:pk>/archive/", views.MatrixArchiveView.as_view(), name="archive"),
    path("<int:pk>/reactivate/", views.MatrixReactivateView.as_view(), name="reactivate"),
]