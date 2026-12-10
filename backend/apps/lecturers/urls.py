from rest_framework.routers import SimpleRouter

from .views import LecturerViewSet

router = SimpleRouter()
router.register("lecturers", LecturerViewSet, basename="lecturer")
urlpatterns = router.urls
