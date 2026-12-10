from django.http import FileResponse, HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit_logs import services as audit
from apps.core.throttles import ReportThrottle

from . import services, tasks
from .builders import REPORTS, available_for
from .models import ReportExport

MAX_PARAMS = 20


def _meta(rtype):
    spec = REPORTS[rtype]
    return {"type": rtype, "title": spec.title, "description": spec.description, "parameters": sorted({"date_from", "date_to", "course", "semester", "department", "programme"} | set(spec.params)),
            "outputs": ["pdf", "xlsx", "json"], "url": f"/api/v1/reports/{rtype}/"}


class ReportCatalogView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="reports_catalog", responses=inline_serializer("ReportCatalog", {"reports": serializers.ListField(child=serializers.DictField())}))
    def get(self, request):
        return Response({"reports": [_meta(k) for k in available_for(request.user)]})


class ReportView(APIView):
    """GET /reports/{type}/?output=pdf|xlsx|json plus the report's parameters. (`output`, not `format`, which DRF reserves.)"""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ReportThrottle]

    @extend_schema(operation_id="reports_generate", parameters=[OpenApiParameter("output", str, enum=["pdf", "xlsx", "json"], description="Default pdf")], responses=dict)
    def get(self, request, rtype):
        output = request.query_params.get("output", "pdf")
        params = {k: v for k, v in request.query_params.items() if k != "output"}
        out = services.generate(request.user, rtype, params, output)
        if output == "json":
            return Response({**out.report.as_dict(), "reference": out.reference})
        audit.record(action="REPORT_EXPORTED", request=request, metadata={"report": rtype, "output": output, "rows": out.report.row_count,
                                                                           "bytes": len(out.content), "reference": out.reference})
        resp = HttpResponse(out.content, content_type=out.content_type)
        resp["Content-Disposition"] = f'attachment; filename="{out.filename}"'
        resp["Cache-Control"] = "no-store"  # reports contain personal data
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class ExportCreateSerializer(serializers.Serializer):
    report = serializers.ChoiceField(choices=list(REPORTS))
    output = serializers.ChoiceField(choices=["pdf", "xlsx"], default="pdf")
    params = serializers.DictField(child=serializers.CharField(allow_blank=True, max_length=200), required=False, default=dict)

    def validate_params(self, value):
        if len(value) > MAX_PARAMS:
            raise serializers.ValidationError("Too many parameters.")
        return value


def _job(job):
    expired = job.status == ReportExport.Status.DONE and (not job.file or (job.expires_at and job.expires_at < timezone.now()))
    return {"id": job.pk, "report": job.report_type, "output": job.file_format, "status": "EXPIRED" if expired else job.status, "error": job.error,
            "rows": job.row_count, "bytes": job.file_size, "created_at": job.created_at, "expires_at": job.expires_at,
            "download_url": f"/api/v1/reports/export/{job.pk}/download/" if job.status == ReportExport.Status.DONE and not expired else None}


class ExportListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ReportThrottle]

    @extend_schema(operation_id="reports_export_list", responses=inline_serializer("ExportJobs", {"jobs": serializers.ListField(child=serializers.DictField())}))
    def get(self, request):
        jobs = ReportExport.objects.filter(requested_by=request.user).order_by("-created_at")[:50]
        return Response([_job(j) for j in jobs])

    @extend_schema(operation_id="reports_export_create", request=ExportCreateSerializer, responses=dict)
    def post(self, request):
        ser = ExportCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        services.check_request(request.user, d["report"], d["params"], d["output"])  # reject bad type, role or parameters up front
        job = ReportExport.objects.create(requested_by=request.user, report_type=d["report"], file_format=d["output"].upper(), parameters=d["params"])
        tasks.generate_export_task.delay(str(job.pk))  # runs inline unless a Celery worker is configured
        job.refresh_from_db()
        return Response(_job(job), status=status.HTTP_201_CREATED)


class ExportDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get(self, request, pk):
        try:
            job = ReportExport.objects.filter(requested_by=request.user, pk=pk).first()
        except Exception:  # noqa: BLE001 - malformed id
            job = None
        if job is None:
            raise NotFound("Export not found.")
        return job

    @extend_schema(operation_id="reports_export_detail", responses=dict)
    def get(self, request, pk):
        return Response(_job(self._get(request, pk)))


class ExportDownloadView(ExportDetailView):
    @extend_schema(operation_id="reports_export_download", responses=bytes)
    def get(self, request, pk):
        job = self._get(request, pk)
        info = _job(job)
        if info["status"] != "DONE":
            raise ValidationError({"detail": "This export is not available for download." if info["status"] != "EXPIRED" else "This export has expired. Generate it again."})
        audit.record(action="REPORT_DOWNLOADED", request=request, target=job, metadata={"report": job.report_type, "output": job.file_format})
        content_type = services.OUTPUTS[job.file_format.lower()][0]
        resp = FileResponse(job.file.open("rb"), as_attachment=True, filename=job.file.name.rsplit("/", 1)[-1], content_type=content_type)
        resp["Cache-Control"] = "no-store"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp
