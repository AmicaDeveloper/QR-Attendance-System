from django.urls import path

from .views import (
    BrandingLogoView,
    BrandingSlideDetailView,
    BrandingSlideListCreateView,
    BrandingView,
    HealthView,
    branding_icon_view,
    branding_manifest_view,
    run_scheduled_command,
)

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("cron/<str:command_name>/", run_scheduled_command, name="scheduled-command"),
    path("branding/", BrandingView.as_view(), name="branding"),
    path("branding/logo/", BrandingLogoView.as_view(), name="branding-logo"),
    path("branding/slides/", BrandingSlideListCreateView.as_view(), name="branding-slides"),
    path("branding/slides/<uuid:pk>/", BrandingSlideDetailView.as_view(), name="branding-slide-detail"),
    path("branding/icon-192.png", branding_icon_view, {"size": 192}, name="branding-icon-192"),
    path("branding/icon-192.png/", branding_icon_view, {"size": 192}),
    path("branding/icon-512.png", branding_icon_view, {"size": 512}, name="branding-icon-512"),
    path("branding/icon-512.png/", branding_icon_view, {"size": 512}),
    path("branding/manifest.webmanifest", branding_manifest_view, name="branding-manifest"),
    path("branding/manifest.webmanifest/", branding_manifest_view),
]
