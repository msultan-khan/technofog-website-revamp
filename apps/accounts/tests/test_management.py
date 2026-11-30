from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.accounts.roles import ADMIN, EDITOR, LEAD_MANAGER, SUPER_ADMIN

from .factories import make_role, make_user, role


class UserManagementAccessTests(TestCase):
    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("manage:user_list"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('manage:user_list')}")

    def test_roles_without_manage_users_get_403(self):
        for key in (ADMIN, EDITOR, LEAD_MANAGER):
            self.client.force_login(make_user(f"{key}@t.test", key))
            for name in ("manage:user_list", "manage:user_create", "manage:role_list", "manage:role_create"):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403, (key, name))

    def test_403_on_post_endpoints_too(self):
        target = make_user("t@t.test", EDITOR)
        self.client.force_login(make_user("lm@t.test", LEAD_MANAGER))
        self.assertEqual(self.client.post(reverse("manage:user_toggle_active", args=[target.pk])).status_code, 403)
        target.refresh_from_db()
        self.assertTrue(target.is_active)


class SuperAdminUserManagementTests(TestCase):
    def setUp(self):
        self.admin = make_user("root@t.test", SUPER_ADMIN, first_name="Root")
        self.client.force_login(self.admin)

    def _create_payload(self, **overrides):
        data = {
            "email": "new@t.test", "first_name": "New", "last_name": "Person", "is_active": "on",
            "job_title": "Writer", "phone": "", "password1": "Good-Password-123", "password2": "Good-Password-123",
            "roles": [role(EDITOR).pk],
        }
        data.update(overrides)
        return data

    def test_create_user_with_role(self):
        response = self.client.post(reverse("manage:user_create"), self._create_payload())
        user = CustomUser.objects.get(email="new@t.test")
        self.assertRedirects(response, reverse("manage:user_detail", args=[user.pk]))
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["Editor"])
        self.assertTrue(user.check_password("Good-Password-123"))
        self.assertEqual(user.profile.job_title, "Writer")

    def test_duplicate_email_rejected_case_insensitively(self):
        make_user("new@t.test")
        response = self.client.post(reverse("manage:user_create"), self._create_payload(email="NEW@t.test"))
        self.assertContains(response, "already exists")

    def test_password_mismatch_and_weak_password(self):
        r1 = self.client.post(reverse("manage:user_create"), self._create_payload(password2="different-Pass-1"))
        self.assertContains(r1, "do not match")
        r2 = self.client.post(reverse("manage:user_create"), self._create_payload(password1="12345678", password2="12345678"))
        self.assertContains(r2, "too short")
        self.assertFalse(CustomUser.objects.filter(email="new@t.test").exists())

    def test_edit_user_changes_roles(self):
        target = make_user("t@t.test", EDITOR)
        response = self.client.post(reverse("manage:user_edit", args=[target.pk]), {
            "email": "t@t.test", "first_name": "T", "last_name": "", "is_active": "on", "job_title": "", "phone": "",
            "roles": [role(LEAD_MANAGER).pk],
        })
        self.assertRedirects(response, reverse("manage:user_detail", args=[target.pk]))
        self.assertEqual(list(target.groups.values_list("name", flat=True)), ["Sales / Lead Manager"])

    def test_cannot_change_own_roles_or_status(self):
        response = self.client.post(reverse("manage:user_edit", args=[self.admin.pk]), {
            "email": "root@t.test", "first_name": "Root", "last_name": "", "job_title": "", "phone": "",
            "roles": [role(EDITOR).pk],
        })
        self.assertEqual(response.status_code, 302)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertTrue(self.admin.is_super_administrator)

    def test_cannot_deactivate_self(self):
        self.client.post(reverse("manage:user_toggle_active", args=[self.admin.pk]))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_toggle_active(self):
        target = make_user("t@t.test", EDITOR)
        self.client.post(reverse("manage:user_toggle_active", args=[target.pk]))
        target.refresh_from_db()
        self.assertFalse(target.is_active)

    def test_last_super_admin_cannot_be_deactivated_or_demoted(self):
        # Actor is a bare superuser (not a role member); the target is the only Super Administrator role member.
        actor = CustomUser.objects.create_superuser("actor@t.test", "Actor-Pass-12345")
        self.admin.groups.remove(role(SUPER_ADMIN))
        only = make_user("only@t.test", SUPER_ADMIN)
        self.client.force_login(actor)
        self.client.post(reverse("manage:user_toggle_active", args=[only.pk]))
        only.refresh_from_db()
        self.assertTrue(only.is_active)
        response = self.client.post(reverse("manage:user_edit", args=[only.pk]), {
            "email": "only@t.test", "first_name": "O", "last_name": "", "is_active": "on", "job_title": "", "phone": "",
            "roles": [role(EDITOR).pk],
        })
        self.assertContains(response, "last active Super Administrator")
        self.assertTrue(only.is_super_administrator)

    def test_set_password_for_other_user(self):
        target = make_user("t@t.test", EDITOR)
        response = self.client.post(reverse("manage:user_set_password", args=[target.pk]), {
            "new_password1": "Reset-By-Admin-42", "new_password2": "Reset-By-Admin-42",
        })
        self.assertRedirects(response, reverse("manage:user_detail", args=[target.pk]))
        target.refresh_from_db()
        self.assertTrue(target.check_password("Reset-By-Admin-42"))

    def test_list_search_filter_and_pagination(self):
        for i in range(25):
            make_user(f"bulk{i:02d}@t.test", EDITOR)
        make_user("findme@t.test", LEAD_MANAGER, first_name="Zelda")
        r = self.client.get(reverse("manage:user_list"), {"q": "zelda"})
        self.assertContains(r, "findme@t.test")
        self.assertNotContains(r, "bulk00@t.test")
        r = self.client.get(reverse("manage:user_list"), {"role": role(LEAD_MANAGER).pk})
        self.assertContains(r, "findme@t.test")
        r = self.client.get(reverse("manage:user_list"))
        self.assertTrue(r.context["is_paginated"])
        self.assertEqual(self.client.get(reverse("manage:user_list"), {"page": 2}).status_code, 200)
        self.assertEqual(self.client.get(reverse("manage:user_list"), {"page": 99}).status_code, 404)


class EscalationTests(TestCase):
    """A delegated user manager must never be able to grant more than they hold."""

    def setUp(self):
        self.user_admin_role = make_role("User Admin", "core.view_dashboard", "core.manage_users")
        self.manager = make_user("manager@t.test", self.user_admin_role)
        self.super = make_user("root@t.test", SUPER_ADMIN)
        self.client.force_login(self.manager)

    def test_super_admin_role_not_offered(self):
        response = self.client.get(reverse("manage:user_create"))
        offered = {g.pk for g in response.context["form"].fields["roles"].queryset}
        self.assertNotIn(role(SUPER_ADMIN).pk, offered)
        self.assertNotIn(role(ADMIN).pk, offered)  # Admin holds permissions the manager lacks
        self.assertIn(self.user_admin_role.pk, offered)

    def test_posting_super_admin_role_id_is_rejected(self):
        self.client.post(reverse("manage:user_create"), {
            "email": "sneaky@t.test", "first_name": "S", "last_name": "", "is_active": "on", "job_title": "", "phone": "",
            "password1": "Good-Password-123", "password2": "Good-Password-123", "roles": [role(SUPER_ADMIN).pk],
        })
        self.assertFalse(CustomUser.objects.filter(email="sneaky@t.test").exists())

    def test_cannot_edit_or_deactivate_super_admin(self):
        self.assertEqual(self.client.get(reverse("manage:user_edit", args=[self.super.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("manage:user_toggle_active", args=[self.super.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("manage:user_set_password", args=[self.super.pk])).status_code, 403)

    def test_editing_keeps_roles_the_actor_cannot_assign(self):
        target = make_user("t@t.test", ADMIN, self.user_admin_role)
        self.client.post(reverse("manage:user_edit", args=[target.pk]), {
            "email": "t@t.test", "first_name": "T", "last_name": "", "is_active": "on", "job_title": "", "phone": "", "roles": [],
        })
        names = set(target.groups.values_list("name", flat=True))
        self.assertEqual(names, {"Administrator"})


class RoleManagementTests(TestCase):
    def setUp(self):
        self.root = make_user("root@t.test", SUPER_ADMIN)
        self.client.force_login(self.root)

    def _perm(self, app, codename):
        return Permission.objects.get(content_type__app_label=app, codename=codename)

    def test_create_role_with_permissions(self):
        response = self.client.post(reverse("manage:role_create"), {
            "name": "Reviewer", "description": "Reviews content",
            "permissions": [self._perm("core", "view_dashboard").pk, self._perm("core", "review_content").pk],
        })
        self.assertRedirects(response, reverse("manage:role_list"))
        group = Group.objects.get(name="Reviewer")
        self.assertEqual(group.permissions.count(), 2)
        self.assertEqual(group.role_profile.description, "Reviews content")

    def test_duplicate_role_name_rejected(self):
        response = self.client.post(reverse("manage:role_create"), {"name": "editor", "permissions": []})
        self.assertContains(response, "already exists")

    def test_system_role_cannot_be_deleted_or_renamed(self):
        editor = role(EDITOR)
        self.client.post(reverse("manage:role_delete", args=[editor.pk]))
        self.assertTrue(Group.objects.filter(pk=editor.pk).exists())
        self.client.post(reverse("manage:role_edit", args=[editor.pk]), {"name": "Renamed", "permissions": [self._perm("core", "view_dashboard").pk]})
        editor.refresh_from_db()
        self.assertEqual(editor.name, "Editor")

    def test_custom_role_can_be_deleted(self):
        group = make_role("Temp", "core.view_dashboard")
        self.client.post(reverse("manage:role_delete", args=[group.pk]))
        self.assertFalse(Group.objects.filter(pk=group.pk).exists())

    def test_super_admin_role_permissions_are_locked(self):
        sa = role(SUPER_ADMIN)
        before = sa.permissions.count()
        self.client.post(reverse("manage:role_edit", args=[sa.pk]), {"name": "x", "permissions": []})
        self.assertEqual(sa.permissions.count(), before)

    def test_edit_system_role_permissions(self):
        editor = role(EDITOR)
        perm = self._perm("core", "publish_content")
        ids = list(editor.permissions.values_list("pk", flat=True)) + [perm.pk]
        self.client.post(reverse("manage:role_edit", args=[editor.pk]), {"name": "Editor", "permissions": ids})
        self.assertTrue(editor.permissions.filter(pk=perm.pk).exists())

    def test_delegated_role_manager_cannot_grant_unheld_permissions(self):
        delegate_role = make_role("Role Admin", "core.view_dashboard", "core.manage_roles")
        delegate = make_user("d@t.test", delegate_role)
        self.client.force_login(delegate)
        self.client.post(reverse("manage:role_create"), {
            "name": "Escalated", "permissions": [self._perm("core", "manage_users").pk],
        })
        group = Group.objects.filter(name="Escalated").first()
        self.assertTrue(group is None or not group.permissions.filter(codename="manage_users").exists())

    def test_reset_only_for_super_admin(self):
        delegate_role = make_role("Role Admin", "core.view_dashboard", "core.manage_roles")
        self.client.force_login(make_user("d@t.test", delegate_role))
        self.assertEqual(self.client.post(reverse("manage:role_reset", args=[role(EDITOR).pk])).status_code, 403)
