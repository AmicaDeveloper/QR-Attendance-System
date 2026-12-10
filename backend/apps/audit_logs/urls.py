from rest_framework.routers import SimpleRouter

from .views import AuditEventViewSet

router = SimpleRouter()
router.register("audit-logs", AuditEventViewSet, basename="audit-log")
urlpatterns = router.urls
