import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User


class Command(BaseCommand):
    help = "First-run setup: create the partner who is also the technical admin."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")
        parser.add_argument("--email", default="")

    def handle(self, username, **o):
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError("That username exists.")
        pw = getpass.getpass("Password (min 12 characters): ")
        if pw != getpass.getpass("Repeat password: "):
            raise CommandError("Passwords differ.")
        user = User(username=username, first_name=o["first_name"], last_name=o["last_name"], email=o["email"],
                    role=User.PARTNER, is_admin=True, all_groups_visibility=True)
        try:
            validate_password(pw, user)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        user.set_password(pw)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Created partner-admin {username}."))
