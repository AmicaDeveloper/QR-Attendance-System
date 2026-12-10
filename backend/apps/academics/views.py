from django.db import transaction
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.viewsets import RoleScopedModelViewSet
from apps.audit_logs import services as audit

from .models import AcademicYear, Semester
from .serializers import AcademicYearSerializer, SemesterSerializer


class AcademicYearViewSet(RoleScopedModelViewSet):
    serializer_class = AcademicYearSerializer
    audit_prefix = "ACADEMIC_YEAR"
    filterset_fields = ["is_active"]
    search_fields = ["label"]
    ordering_fields = ["start_date", "label"]

    def base_queryset(self):
        return AcademicYear.objects.all()

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        year = self.get_object()
        with transaction.atomic():
            AcademicYear.objects.exclude(pk=year.pk).filter(is_active=True).update(is_active=False)
            Semester.objects.exclude(academic_year=year).filter(is_active=True).update(is_active=False)
            year.is_active = True
            year.save(update_fields=["is_active", "updated_at"])
        audit.record(action="ACADEMIC_YEAR_ACTIVATED", request=request, target=year)
        return Response(self.get_serializer(year).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        year = self.get_object()
        with transaction.atomic():
            Semester.objects.filter(academic_year=year, is_active=True).update(is_active=False)
            year.is_active = False
            year.save(update_fields=["is_active", "updated_at"])
        audit.record(action="ACADEMIC_YEAR_DEACTIVATED", request=request, target=year)
        return Response(self.get_serializer(year).data)


class SemesterViewSet(RoleScopedModelViewSet):
    serializer_class = SemesterSerializer
    audit_prefix = "SEMESTER"
    filterset_fields = ["academic_year", "is_active", "number"]
    ordering_fields = ["start_date", "number"]

    def base_queryset(self):
        return Semester.objects.select_related("academic_year")

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        sem = self.get_object()
        if not sem.academic_year.is_active:
            raise ValidationError({"detail": "Activate the academic year first."})
        with transaction.atomic():
            Semester.objects.exclude(pk=sem.pk).filter(is_active=True).update(is_active=False)
            sem.is_active = True
            sem.save(update_fields=["is_active", "updated_at"])
        audit.record(action="SEMESTER_ACTIVATED", request=request, target=sem)
        return Response(self.get_serializer(sem).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        sem = self.get_object()
        sem.is_active = False
        sem.save(update_fields=["is_active", "updated_at"])
        audit.record(action="SEMESTER_DEACTIVATED", request=request, target=sem)
        return Response(self.get_serializer(sem).data)
