from .models import CourseEnrolment


def enrol_many(course, students):
    """Enrol (or re-activate) students in a course. Returns counts; caller wraps in a transaction."""
    existing = {e.student_id: e for e in CourseEnrolment.objects.filter(course=course, student__in=students)}
    created, reactivated, already = [], [], 0
    for s in students:
        e = existing.get(s.pk)
        if e is None:
            created.append(CourseEnrolment(student=s, course=course))
        elif e.status == CourseEnrolment.Status.DROPPED:
            e.status = CourseEnrolment.Status.ACTIVE
            e.save(update_fields=["status", "updated_at"])
            reactivated.append(e)
        else:
            already += 1
    CourseEnrolment.objects.bulk_create(created)
    return {"enrolled": len(created), "reactivated": len(reactivated), "already_enrolled": already}
