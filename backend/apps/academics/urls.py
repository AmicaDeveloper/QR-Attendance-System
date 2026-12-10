from rest_framework.routers import SimpleRouter

from .views import AcademicYearViewSet, SemesterViewSet

router = SimpleRouter()
router.register("academic-years", AcademicYearViewSet, basename="academic-year")
router.register("semesters", SemesterViewSet, basename="semester")
urlpatterns = router.urls
