from rest_framework.throttling import SimpleRateThrottle


class IPRateThrottle(SimpleRateThrottle):
    """Per-client-IP throttle for a named scope (rates come from DEFAULT_THROTTLE_RATES)."""

    scope = None

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginThrottle(IPRateThrottle):
    scope = "login"


class PasswordResetThrottle(IPRateThrottle):
    scope = "password_reset"


class CheckInThrottle(SimpleRateThrottle):
    """Per-user throttle for QR check-in (used from Phase 6)."""

    scope = "check_in"

    def get_cache_key(self, request, view):
        ident = request.user.pk if request.user and request.user.is_authenticated else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class QRIssueThrottle(SimpleRateThrottle):
    """Per-user limit on QR token issuance (a display refreshes roughly every 25 s)."""

    scope = "qr_issue"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class ReportThrottle(SimpleRateThrottle):
    """Report generation is comparatively expensive; limit it per user."""

    scope = "reports"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}
