"""
LoginRequiredMiddleware: every page needs a log-in except the login page and static files.
CurrentCompanyMiddleware: sets request.company to the company chosen in the top bar,
and request.companies to the companies this user may open.
"""
from urllib.parse import quote

from django.shortcuts import redirect

OPEN_PATHS = ("/login/", "/static/", "/favicon")


class LoginRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated and not request.path.startswith(OPEN_PATHS):
            return redirect(f"/login/?next={quote(request.get_full_path())}")
        return self.get_response(request)


def companies_for(user):
    from masters.models import Company
    if not user.is_authenticated:
        return Company.objects.none()
    if user.is_superuser:
        return Company.objects.all()
    return Company.objects.filter(user_access__user=user)


class CurrentCompanyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.company = None
        request.companies = []
        if request.user.is_authenticated:
            allowed = list(companies_for(request.user).filter(is_active=True))
            request.companies = allowed
            chosen = request.session.get("company_id")
            request.company = next((c for c in allowed if c.pk == chosen), None)
            if request.company is None and allowed:
                request.company = allowed[0]
                request.session["company_id"] = allowed[0].pk
        return self.get_response(request)
