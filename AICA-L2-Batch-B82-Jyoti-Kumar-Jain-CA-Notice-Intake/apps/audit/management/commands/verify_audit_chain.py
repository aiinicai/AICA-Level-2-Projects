from django.core.management.base import BaseCommand, CommandError

from apps.audit.models import verify_chain


class Command(BaseCommand):
    help = "Verify the audit log hash chain."

    def handle(self, *args, **opts):
        ok, bad = verify_chain()
        if not ok:
            raise CommandError(f"Audit chain broken at row {bad}")
        self.stdout.write(self.style.SUCCESS("Audit chain OK"))
