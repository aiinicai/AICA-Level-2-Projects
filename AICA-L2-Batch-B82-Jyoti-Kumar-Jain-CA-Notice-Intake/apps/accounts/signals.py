from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from apps.audit.services import audit_event
from apps.core.middleware import get_client_ip

from .models import LoginHistory


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    user.clear_failures()
    LoginHistory.objects.create(user=user, username_tried=user.username, ip=get_client_ip(request),
                                event=LoginHistory.LOGIN, success=True)
    audit_event("LOGIN", user, user=user)


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if user is None:
        return
    event = LoginHistory.TIMEOUT if getattr(request, "_ca_timeout", False) else LoginHistory.LOGOUT
    LoginHistory.objects.create(user=user, username_tried=user.username, ip=get_client_ip(request),
                                event=event, success=True)
    audit_event(event, user, user=user)


@receiver(user_login_failed)
def on_failed(sender, credentials, request=None, **kwargs):
    from .models import User

    username = (credentials or {}).get("username", "")[:150]
    user = User.objects.filter(username__iexact=username).first()
    if user and not user.is_locked():
        user.register_failure()
    LoginHistory.objects.create(
        user=user, username_tried=username, ip=get_client_ip(request),
        event=LoginHistory.LOCKED if (user and user.is_locked()) else LoginHistory.FAILED, success=False,
    )
    audit_event("LOGIN_FAILED", object_type="accounts.user", object_id=user.pk if user else "",
                diff={"username": username})
