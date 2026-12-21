"""Request-scoped helpers: current user and IP for the audit log; security headers."""
import threading

_state = threading.local()


def get_current_request():
    return getattr(_state, "request", None)


def get_current_user():
    req = get_current_request()
    user = getattr(req, "user", None) if req else None
    if user is not None and user.is_authenticated:
        return user
    return getattr(_state, "actor", None)


def get_client_ip(request=None):
    request = request or get_current_request()
    if not request:
        return None
    # Only trust X-Forwarded-For from the local reverse proxy.
    remote = request.META.get("REMOTE_ADDR")
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    if fwd and remote in ("127.0.0.1", "::1"):
        return fwd.split(",")[0].strip()
    return remote


class acting_as:
    """Context manager for non-request code (commands, worker) to set the audit actor."""

    def __init__(self, user):
        self.user = user

    def __enter__(self):
        self.prev = getattr(_state, "actor", None)
        _state.actor = self.user
        return self

    def __exit__(self, *exc):
        _state.actor = self.prev


class CurrentRequestMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _state.request = request
        try:
            return self.get_response(request)
        finally:
            _state.request = None


class SecurityHeadersMiddleware:
    """CSP: everything is vendored, so only 'self' is allowed."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
        response.setdefault("Referrer-Policy", "same-origin")
        return response
