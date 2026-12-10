from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers as drf_serializers
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit_logs import services as audit
from apps.audit_logs.models import AuditEvent
from apps.core.throttles import LoginThrottle, PasswordResetThrottle

from . import services
from .models import User
from .serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProfileSerializer,
)

DETAIL_RESPONSE = inline_serializer("Detail", {"detail": drf_serializers.CharField()})
ACCESS_RESPONSE = inline_serializer("AccessToken", {"access": drf_serializers.CharField()})


class InvalidCredentials(APIException):
    status_code = 401
    default_detail = "Invalid email or password."
    default_code = "invalid_credentials"


class SessionExpired(APIException):
    status_code = 401
    default_detail = "Your session has expired. Please sign in again."
    default_code = "session_expired"


def _set_refresh_cookie(response, refresh):
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        str(refresh),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response):
    response.delete_cookie(settings.REFRESH_COOKIE_NAME, path=settings.REFRESH_COOKIE_PATH, samesite=settings.REFRESH_COOKIE_SAMESITE)


def _profile(user):
    user = User.objects.prefetch_related("user_roles__role").select_related().get(pk=user.pk)
    return ProfileSerializer(user).data


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [LoginThrottle]

    @extend_schema(request=LoginSerializer, responses=inline_serializer("LoginResponse", {"access": drf_serializers.CharField(), "user": ProfileSerializer()}), description="Returns an access token; the refresh token is set as an HttpOnly cookie.")
    def post(self, request):
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = services.authenticate(request, ser.validated_data["email"], ser.validated_data["password"])
        if user is None:
            raise InvalidCredentials()
        refresh = RefreshToken.for_user(user)
        response = Response({"access": str(refresh.access_token), "user": _profile(user)})
        _set_refresh_cookie(response, refresh)
        return response


class RefreshView(APIView):
    """Reads the refresh token from the HttpOnly cookie only; rotates it and blacklists the old one."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=None, responses=ACCESS_RESPONSE, description="Rotates the refresh cookie and returns a new access token.")
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if not raw:
            raise SessionExpired()
        try:
            ser = TokenRefreshSerializer(data={"refresh": raw})
            ser.is_valid(raise_exception=True)
        except Exception:  # noqa: BLE001 - invalid, expired, blacklisted, or inactive user all look the same
            response = Response({"success": False, "error": {"code": "session_expired", "message": SessionExpired.default_detail, "details": None}}, status=401)
            _clear_refresh_cookie(response)
            return response
        response = Response({"access": ser.validated_data["access"]})
        _set_refresh_cookie(response, ser.validated_data["refresh"])
        return response


class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=None, responses=DETAIL_RESPONSE)
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        actor = None
        if raw:
            try:
                token = RefreshToken(raw)
                actor = User.objects.filter(pk=token["user_id"]).first()
                token.blacklist()
            except TokenError:
                pass
        if actor:
            audit.record(action="LOGOUT", request=request, actor=actor)
        response = Response({"detail": "Signed out."})
        _clear_refresh_cookie(response)
        return response


class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=ProfileSerializer)
    def get(self, request):
        return Response(_profile(request.user))

    @extend_schema(request=ProfileSerializer, responses=ProfileSerializer)
    def patch(self, request):
        ser = ProfileSerializer(request.user, data=request.data, partial=True, context={"request": request})
        ser.is_valid(raise_exception=True)
        ser.save()
        audit.record(action="PROFILE_UPDATED", request=request, target=request.user, metadata={"fields": sorted(ser.validated_data)})
        return Response(_profile(request.user))


class AvatarView(APIView):
    """Upload (multipart field "image") or remove the signed-in user's profile photo."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    @extend_schema(request=inline_serializer("AvatarUpload", {"image": drf_serializers.ImageField()}), responses=ProfileSerializer)
    def post(self, request):
        upload = request.FILES.get("image")
        if upload is None:
            raise ValidationError({"image": "Choose a photo to upload."})
        request.user.avatar = services.build_avatar_data_url(upload)
        request.user.save(update_fields=["avatar", "updated_at"])
        audit.record(action="PROFILE_UPDATED", request=request, target=request.user, metadata={"fields": ["avatar"]})
        return Response(_profile(request.user))

    @extend_schema(request=None, responses=ProfileSerializer)
    def delete(self, request):
        request.user.avatar = ""
        request.user.save(update_fields=["avatar", "updated_at"])
        audit.record(action="PROFILE_UPDATED", request=request, target=request.user, metadata={"fields": ["avatar"]})
        return Response(_profile(request.user))


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [PasswordResetThrottle]

    @extend_schema(request=PasswordResetRequestSerializer, responses=DETAIL_RESPONSE)
    def post(self, request):
        ser = PasswordResetRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        email = ser.validated_data["email"].strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            services.send_password_reset_email(user)
        audit.record(action="PASSWORD_RESET_REQUESTED", request=request, actor=user, actor_label=email, target=user)
        # Same response whether or not the account exists.
        return Response({"detail": "If the account exists, a reset link has been sent."})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [PasswordResetThrottle]

    @extend_schema(request=PasswordResetConfirmSerializer, responses=DETAIL_RESPONSE)
    def post(self, request):
        ser = PasswordResetConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        invalid = ValidationError({"token": "This reset link is invalid or has expired."})
        try:
            pk = force_str(urlsafe_base64_decode(ser.validated_data["uid"]))
            user = User.objects.get(pk=pk, is_active=True)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError, DjangoValidationError):
            audit.record(action="PASSWORD_RESET_FAILED", request=request, outcome=AuditEvent.Outcome.FAILURE)
            raise invalid
        if not default_token_generator.check_token(user, ser.validated_data["token"]):
            audit.record(action="PASSWORD_RESET_FAILED", request=request, actor=user, outcome=AuditEvent.Outcome.FAILURE)
            raise invalid
        try:
            validate_password(ser.validated_data["new_password"], user)
        except DjangoValidationError as exc:
            raise ValidationError({"new_password": list(exc.messages)})
        with transaction.atomic():
            user.set_password(ser.validated_data["new_password"])
            user.failed_login_count = 0
            user.locked_until = None
            user.must_change_password = False
            user.password_changed_at = timezone.now()
            user.save()
            services.revoke_all_refresh_tokens(user)
        audit.record(action="PASSWORD_RESET_COMPLETED", request=request, actor=user, target=user)
        return Response({"detail": "Password updated. You can now sign in."})


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=ChangePasswordSerializer, responses=ACCESS_RESPONSE)
    def post(self, request):
        ser = ChangePasswordSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        user = request.user
        with transaction.atomic():
            user.set_password(ser.validated_data["new_password"])
            user.must_change_password = False
            user.password_changed_at = timezone.now()
            user.save()
            services.revoke_all_refresh_tokens(user)
        audit.record(action="PASSWORD_CHANGED", request=request, target=user)
        refresh = RefreshToken.for_user(user)
        response = Response({"access": str(refresh.access_token)})
        _set_refresh_cookie(response, refresh)
        return response
