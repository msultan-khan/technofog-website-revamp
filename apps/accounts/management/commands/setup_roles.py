from django.core.management.base import BaseCommand

from apps.accounts.models import RoleProfile
from apps.accounts.roles import DEFAULT_ROLES, reset_role_to_defaults, sync_default_roles


class Command(BaseCommand):
    help = "Create missing system roles and apply new default permissions. --reset restores shipped defaults."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Overwrite system role permissions with defaults.")

    def handle(self, *args, **opts):
        sync_default_roles()
        if opts["reset"]:
            for profile in RoleProfile.objects.filter(key__in=DEFAULT_ROLES):
                reset_role_to_defaults(profile)
        for profile in RoleProfile.objects.select_related("group"):
            count = profile.group.permissions.count()
            self.stdout.write(f"{profile.group.name}: {count} permission(s)")
        self.stdout.write(self.style.SUCCESS("Roles are in sync."))
