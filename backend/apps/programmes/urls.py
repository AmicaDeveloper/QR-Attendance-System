from rest_framework.routers import SimpleRouter

from .views import ProgrammeViewSet

router = SimpleRouter()
router.register("programmes", ProgrammeViewSet, basename="programme")
urlpatterns = router.urls
