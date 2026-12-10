from apps.notifications import services as ns
from apps.notifications.models import Notification as N


def assignment_changed(assignment, ended):
    ns.later(lambda: ns.notify([assignment.lecturer.user_id], N.Type.COURSE_ASSIGNMENT, "Course assignment ended" if ended else "New course assignment",
                               f"{assignment.course.code} — {assignment.course.title}", {"course": str(assignment.course_id), "ended": ended}))
