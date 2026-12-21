from django.utils import timezone

from .permissions import capabilities


def app_context(request):
    user = getattr(request, "user", None)
    caps = capabilities(user) if user else set()
    setup_needed = False
    if "manage_settings" in caps:
        from .models import AppFolders

        setup_needed = not AppFolders.objects.filter(pk=1, completed_at__isnull=False).exists()
    mail_alert = []
    if "manage_settings" in caps:
        from apps.intake.models import MailAccount

        mail_alert = list(MailAccount.objects.filter(enabled=True, consecutive_failures__gte=3)
                          .values_list("address", flat=True))
    return {"caps": caps, "today": timezone.localdate(), "setup_needed": setup_needed, "mail_alert": mail_alert}
