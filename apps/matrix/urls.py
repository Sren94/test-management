from django.urls import path

from . import views

app_name = "matrix"

urlpatterns = [
    path("", views.MatrixListView.as_view(), name="list"),
    path("new/", views.MatrixCreateView.as_view(), name="create"),
    path("<int:pk>/", views.MatrixDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.MatrixUpdateView.as_view(), name="update"),
    path("<int:pk>/archive/", views.MatrixArchiveView.as_view(), name="archive"),
    path("<int:pk>/reactivate/", views.MatrixReactivateView.as_view(), name="reactivate"),
    path("<int:pk>/import/upload/", views.ImportUploadView.as_view(), name="import_upload"),
    path("<int:pk>/import/preview/", views.ImportPreviewView.as_view(), name="import_preview"),
    path("<int:pk>/import/save/", views.ImportSaveView.as_view(), name="import_save"),
    path("<int:pk>/import/cancel/", views.ImportCancelView.as_view(), name="import_cancel"),
    path("<int:pk>/cases/<int:case_pk>/update/", views.CaseFieldUpdateView.as_view(), name="case_update"),
    path("<int:pk>/supplies/", views.MatrixSuppliesView.as_view(), name="supplies"),
    path("<int:pk>/supplies/detail/", views.MatrixSuppliesDetailView.as_view(), name="supplies_detail"),
    path("<int:pk>/supplies/upload/", views.SuppliesUploadView.as_view(), name="supplies_upload"),
    path("<int:pk>/supplies/preview/", views.SuppliesPreviewView.as_view(), name="supplies_preview"),
    path("<int:pk>/supplies/save/", views.SuppliesSaveView.as_view(), name="supplies_save"),
    path("<int:pk>/supplies/cancel/", views.SuppliesCancelView.as_view(), name="supplies_cancel"),
    path("<int:pk>/supplies/group/update/", views.SupplyGroupUpdateView.as_view(), name="supply_group_update"),
    path("<int:pk>/notes/", views.MatrixNotesView.as_view(), name="notes"),
    path("<int:pk>/notes/create/", views.NoteCreateView.as_view(), name="note_create"),
    path("<int:pk>/notes/<int:note_pk>/update/", views.NoteUpdateView.as_view(), name="note_update"),
    path("<int:pk>/events/", views.MatrixEventsView.as_view(), name="events"),
    path("<int:pk>/events/create/", views.EventCreateView.as_view(), name="event_create"),
    path("<int:pk>/events/<int:event_pk>/update/", views.EventUpdateView.as_view(), name="event_update"),
    path("<int:pk>/defects/", views.MatrixDefectsView.as_view(), name="defects"),
    path("<int:pk>/defects/create/", views.DefectCreateView.as_view(), name="defect_create"),
    path("<int:pk>/defects/<int:defect_pk>/update/", views.DefectUpdateView.as_view(), name="defect_update"),
    path("<int:pk>/change-requests/", views.MatrixChangeRequestsView.as_view(), name="change_requests"),
    path("<int:pk>/change-requests/create/", views.ChangeRequestCreateView.as_view(), name="change_request_create"),
    path("<int:pk>/change-requests/<int:change_pk>/update/", views.ChangeRequestUpdateView.as_view(), name="change_request_update"),
    path("<int:pk>/execution-history/", views.MatrixExecutionHistoryView.as_view(), name="execution_history"),
    path("<int:pk>/execution-history/create/", views.ExecutionHistoryCreateView.as_view(), name="execution_history_create"),
    path("<int:pk>/execution-history/<int:record_pk>/update/", views.ExecutionHistoryUpdateView.as_view(), name="execution_history_update"),
    path("<int:pk>/invoices/", views.MatrixInvoicesView.as_view(), name="invoices"),
    path("<int:pk>/invoices/create/", views.InvoiceCreateView.as_view(), name="invoice_create"),
    path("<int:pk>/invoices/<int:invoice_pk>/update/", views.InvoiceUpdateView.as_view(), name="invoice_update"),
]