from django.urls import path

from .views import ExportDetailView, ExportDownloadView, ExportListCreateView, ReportCatalogView, ReportView

urlpatterns = [
    path("reports/", ReportCatalogView.as_view(), name="report-catalog"),
    path("reports/export/", ExportListCreateView.as_view(), name="report-export"),
    path("reports/export/<uuid:pk>/", ExportDetailView.as_view(), name="report-export-detail"),
    path("reports/export/<uuid:pk>/download/", ExportDownloadView.as_view(), name="report-export-download"),
    path("reports/<slug:rtype>/", ReportView.as_view(), name="report"),
]
