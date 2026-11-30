from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import TestCase

from apps.accounts.models import RoleProfile
from apps.accounts.roles import DEFAULT_ROLES, EDITOR, SUPER_ADMIN, reset_role_to_defaults, sync_default_roles

from .factories import make_user


class DefaultRoleTests(TestCase):
    def test_all_system_roles_exist_after_migrate(self):
        keys = set(RoleProfile.objects.filter(is_system=True).values_list("key", flat=True))
        self.assertEqual(keys, set(DEFAULT_ROLES))
        names = set(Group.objects.values_list("name", flat=True))
        self.assertIn("Super Administrator", names)
        self.assertIn("Sales / Lead Manager", names)

    def test_super_admin_role_holds_every_permission(self):
        group = RoleProfile.objects.get(key=SUPER_ADMIN).group
        self.assertEqual(group.permissions.count(), Permission.objects.count())

    def test_every_role_can_open_dashboard(self):
        for key in DEFAULT_ROLES:
            user = make_user(f"{key}@t.test", key)
            self.assertTrue(user.has_perm("core.view_dashboard"), key)

    def test_sync_is_idempotent_and_respects_admin_removals(self):
        editor = RoleProfile.objects.get(key=EDITOR).group
        perm = editor.permissions.get(codename="view_dashboard")
        editor.permissions.remove(perm)
        sync_default_roles()
        sync_default_roles()
        self.assertFalse(editor.permissions.filter(pk=perm.pk).exists())
        self.assertEqual(RoleProfile.objects.filter(key=EDITOR).count(), 1)

    def test_reset_restores_defaults(self):
        profile = RoleProfile.objects.get(key=EDITOR)
        profile.group.permissions.clear()
        reset_role_to_defaults(profile)
        self.assertTrue(profile.group.permissions.filter(codename="view_dashboard").exists())

    def test_unknown_permission_strings_are_skipped_not_errors(self):
        from apps.accounts import roles

        original = roles.DEFAULT_ROLES[EDITOR]["permissions"]
        roles.DEFAULT_ROLES[EDITOR]["permissions"] = original + ["future.does_not_exist"]
        try:
            call_command("setup_roles", verbosity=0)
        finally:
            roles.DEFAULT_ROLES[EDITOR]["permissions"] = original
        self.assertTrue(RoleProfile.objects.get(key=EDITOR).group.permissions.filter(codename="change_contentitem").exists())

    def test_bootstrap_admin_creates_super_administrator(self):
        import os

        os.environ["DJANGO_BOOTSTRAP_PASSWORD"] = "Very-Strong-Pass-2026"
        try:
            call_command("bootstrap_admin", email="Boss@Example.com", no_input=True, stdout=open(os.devnull, "w"))
        finally:
            del os.environ["DJANGO_BOOTSTRAP_PASSWORD"]
        from apps.accounts.models import CustomUser

        user = CustomUser.objects.get(email="boss@example.com")
        self.assertTrue(user.is_super_administrator)
        self.assertTrue(user.check_password("Very-Strong-Pass-2026"))

    def test_bootstrap_admin_rejects_weak_password(self):
        import os

        from django.core.management.base import CommandError

        os.environ["DJANGO_BOOTSTRAP_PASSWORD"] = "password"
        try:
            with self.assertRaises(CommandError):
                call_command("bootstrap_admin", email="weak@example.com", no_input=True)
        finally:
            del os.environ["DJANGO_BOOTSTRAP_PASSWORD"]
