"""Development helper: one user per role, for testing permissions. Refuses to run with DEBUG off."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import CustomUser, RoleProfile
from apps.accounts.roles import DEFAULT_ROLES, sync_default_roles


class Command(BaseCommand):
    help = "Create demo users (one per role) for local testing. DEBUG only."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Password for every demo user.")
        parser.add_argument("--domain", default="example.com")

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError("seed_demo_users is only available with DEBUG=True.")
        sync_default_roles()
        for key, spec in DEFAULT_ROLES.items():
            email = f"{key}@{opts['domain']}"
            user, created = CustomUser.objects.get_or_create(
                email=email, defaults={"first_name": spec["name"].split(" ")[0], "last_name": "Demo"}
            )
            user.set_password(opts["password"])
            user.is_active = True
            user.save()
            user.groups.set([RoleProfile.objects.get(key=key).group])
            self.stdout.write(f"{'Created' if created else 'Updated'} {email} ({spec['name']})")
