"""Create (or promote) the first Super Administrator.

    python manage.py bootstrap_admin --email admin@example.com --first-name Ada
    DJANGO_BOOTSTRAP_PASSWORD=... python manage.py bootstrap_admin --email ... --no-input
"""
import getpass
import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import CustomUser
from apps.accounts.roles import super_admin_group, sync_default_roles


class Command(BaseCommand):
    help = "Create or promote a Super Administrator account."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")
        parser.add_argument("--no-input", action="store_true", help="Read the password from DJANGO_BOOTSTRAP_PASSWORD.")

    @transaction.atomic
    def handle(self, *args, **opts):
        sync_default_roles()
        group = super_admin_group()
        if group is None:
            raise CommandError("Roles are missing. Run 'python manage.py migrate' first.")
        email = CustomUser.objects.normalize_email(opts["email"]).lower()
        user = CustomUser.objects.filter(email__iexact=email).first()

        if user is None:
            password = self._password(opts, email)
            user = CustomUser.objects.create_superuser(
                email=email, password=password, first_name=opts["first_name"], last_name=opts["last_name"]
            )
            action = "Created"
        else:
            user.is_active = True
            user.is_superuser = True
            user.is_staff = True
            user.save(update_fields=["is_active", "is_superuser", "is_staff"])
            action = "Promoted existing user"
        user.groups.add(group)
        self.stdout.write(self.style.SUCCESS(f"{action} {email} as Super Administrator."))

    def _password(self, opts, email):
        if opts["no_input"]:
            password = os.environ.get("DJANGO_BOOTSTRAP_PASSWORD", "")
            if not password:
                raise CommandError("Set DJANGO_BOOTSTRAP_PASSWORD when using --no-input.")
        else:
            password = getpass.getpass("Password: ")
            if password != getpass.getpass("Password (again): "):
                raise CommandError("Passwords do not match.")
        try:
            validate_password(password, CustomUser(email=email, first_name=opts["first_name"]))
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages))
        return password
