from django.urls import path
from rest_framework.routers import SimpleRouter

from .revision_views import RevisionViewSet
from .record_views import CorrectionRequestViewSet, RecordViewSet, StatisticsView
from .views import CheckInView, RuleViewSet, SessionViewSet

router = SimpleRouter()
router.register("attendance/sessions", SessionViewSet, basename="attendance-session")
router.register("attendance/rules", RuleViewSet, basename="attendance-rule")
router.register("attendance/revisions", RevisionViewSet, basename="attendance-revision")
router.register("attendance/records", RecordViewSet, basename="attendance-record")
router.register("attendance/corrections", CorrectionRequestViewSet, basename="attendance-correction")
urlpatterns = [
    path("attendance/check-in/", CheckInView.as_view(), name="attendance-check-in"),
    path("attendance/statistics/", StatisticsView.as_view(), name="attendance-statistics"),
    *router.urls,
]
