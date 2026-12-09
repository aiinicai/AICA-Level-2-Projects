from django.conf import settings

from .permissions import is_admin, user_rights


def app_context(request):
    """Values every page template can use."""
    user = getattr(request, "user", None)
    return {
        "APP_NAME": settings.APP_NAME,
        "APP_TAGLINE": settings.APP_TAGLINE,
        "company": getattr(request, "company", None),
        "companies": getattr(request, "companies", []),
        "rights": user_rights(user) if user and user.is_authenticated else set(),
        "is_admin": is_admin(user),
    }
