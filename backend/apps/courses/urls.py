from rest_framework.routers import SimpleRouter

from .views import CourseAssignmentViewSet, CourseViewSet

router = SimpleRouter()
router.register("courses", CourseViewSet, basename="course")
router.register("course-assignments", CourseAssignmentViewSet, basename="course-assignment")
urlpatterns = router.urls
