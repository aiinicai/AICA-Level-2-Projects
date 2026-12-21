"""Import a master from Excel the same way as Masters > Bulk upload (preview rules, duplicates skipped).

    python manage.py import_master task_type imports\\task_type_work_import.xlsx --user <admin username> [--commit]

Without --commit it only shows the preview summary.
"""
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.core.middleware import acting_as
from apps.masters.bulk import commit, parse, summary
from apps.masters.models import BulkUpload
from apps.masters.registry import MASTERS


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("master")
        p.add_argument("path")
        p.add_argument("--user", required=True)
        p.add_argument("--commit", action="store_true")

    def handle(self, master, path, user, commit=False, **kw):
        spec = MASTERS.get(master)
        if not spec or not spec.bulk:
            raise CommandError(f"No bulk upload for '{master}'.")
        u = User.objects.filter(username=user, is_active=True).first()
        if not u:
            raise CommandError(f"No active user '{user}'.")
        with open(path, "rb") as fh:
            rows, err = parse(spec, fh)
        if err:
            raise CommandError(err)
        self.stdout.write(f"{master}: {summary(rows)}")
        for r in rows:
            if r["status"] in ("ERROR", "DUPLICATE"):
                self.stdout.write(f"  row {r['row']} {r['status']}: {'; '.join(r['messages'])}")
        if commit:
            with acting_as(u):
                up = BulkUpload.objects.create(master=master, file_name=path[-200:], uploaded_by=u, rows=rows)
                n = _commit(spec, up)
                up.status, up.summary = BulkUpload.COMMITTED, summary(rows)
                up.save(update_fields=["status", "summary"])
            self.stdout.write(f"created {n}")


_commit = commit
