from django.urls import path

from . import auth_views as v

urlpatterns = [
    path("login/", v.LoginView.as_view(), name="auth-login"),
    path("refresh/", v.RefreshView.as_view(), name="auth-refresh"),
    path("logout/", v.LogoutView.as_view(), name="auth-logout"),
    path("password-reset/", v.PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path("password-reset/confirm/", v.PasswordResetConfirmView.as_view(), name="auth-password-reset-confirm"),
    path("change-password/", v.ChangePasswordView.as_view(), name="auth-change-password"),
    path("profile/", v.ProfileView.as_view(), name="auth-profile"),
    path("profile/avatar/", v.AvatarView.as_view(), name="auth-profile-avatar"),
]
