import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import reverse

PUBLIC_PREFIXES = ("/accounts/login/", "/static/")


class SessionTimeoutMiddleware:
    """Idle timeout and absolute timeout (PERMISSIONS.md section 6)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            now = time.time()
            last = request.session.get("ca_last_activity", now)
            started = request.session.setdefault("ca_login_at", now)
            idle = now - last > settings.CA_IDLE_TIMEOUT_MINUTES * 60
            absolute = now - started > settings.CA_ABSOLUTE_TIMEOUT_HOURS * 3600
            if idle or absolute:
                request._ca_timeout = True
                logout(request)
                messages.info(request, "Your session timed out. Please log in again.")
                return redirect(reverse("login"))
            request.session["ca_last_activity"] = now
        return self.get_response(request)


class LoginRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated and not request.path.startswith(PUBLIC_PREFIXES):
            return redirect(f"{reverse('login')}?next={request.path}")
        return self.get_response(request)
