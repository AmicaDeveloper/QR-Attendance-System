import re

from rest_framework import serializers

from .models import AcademicYear, Semester

LABEL_RE = re.compile(r"^(\d{4})/(\d{4})$")


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = ["id", "label", "start_date", "end_date", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "is_active", "created_at", "updated_at"]  # use activate/deactivate actions

    def validate_label(self, value):
        m = LABEL_RE.match(value.strip())
        if not m or int(m.group(2)) != int(m.group(1)) + 1:
            raise serializers.ValidationError("Use the format YYYY/YYYY with consecutive years, e.g. 2026/2027.")
        return value.strip()

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end:
            if end <= start:
                raise serializers.ValidationError({"end_date": "End date must be after the start date."})
            overlap = AcademicYear.objects.filter(start_date__lte=end, end_date__gte=start)
            if self.instance:
                overlap = overlap.exclude(pk=self.instance.pk)
            if overlap.exists():
                raise serializers.ValidationError("Dates overlap with another academic year.")
        label = attrs.get("label")
        if label and AcademicYear.objects.filter(label=label).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError({"label": "This academic year already exists."})
        return attrs


class SemesterSerializer(serializers.ModelSerializer):
    academic_year_label = serializers.CharField(source="academic_year.label", read_only=True)

    class Meta:
        model = Semester
        fields = ["id", "academic_year", "academic_year_label", "number", "start_date", "end_date",
                  "registration_start", "registration_end", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "is_active", "created_at", "updated_at"]

    def validate(self, attrs):
        g = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        year, number, start, end = g("academic_year"), g("number"), g("start_date"), g("end_date")
        errors = {}
        if number is not None and not 1 <= number <= 4:
            errors["number"] = "Semester number must be between 1 and 4."
        if start and end and end <= start:
            errors["end_date"] = "End date must be after the start date."
        if year and start and end and not errors and not (year.start_date <= start and end <= year.end_date):
            errors["start_date"] = "Semester dates must fall within the academic year."
        rs, re_ = g("registration_start"), g("registration_end")
        if rs and re_ and re_ < rs:
            errors["registration_end"] = "Registration end cannot precede its start."
        if errors:
            raise serializers.ValidationError(errors)
        pk = getattr(self.instance, "pk", None)
        if Semester.objects.filter(academic_year=year, number=number).exclude(pk=pk).exists():
            raise serializers.ValidationError({"number": "This semester already exists for the academic year."})
        if Semester.objects.filter(academic_year=year, start_date__lte=end, end_date__gte=start).exclude(pk=pk).exists():
            raise serializers.ValidationError("Dates overlap with another semester in this academic year.")
        return attrs
