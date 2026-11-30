from django.test import TestCase
from django.urls import reverse

from apps.accounts.roles import EDITOR, LEAD_MANAGER, SUPER_ADMIN
from apps.accounts.tests.factories import make_user
from apps.dashboard.sidebar import build_sidebar


def labels(sidebar):
    return [item["label"] for section in sidebar for item in section["items"]]


class DashboardAccessTests(TestCase):
    def test_requires_login(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('dashboard:home')}")

    def test_user_without_role_gets_403(self):
        self.client.force_login(make_user("norole@t.test"))
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "errors/403.html")

    def test_every_role_reaches_home(self):
        for key in (SUPER_ADMIN, EDITOR, LEAD_MANAGER):
            self.client.force_login(make_user(f"{key}@t.test", key))
            response = self.client.get(reverse("dashboard:home"))
            self.assertEqual(response.status_code, 200, key)

    def test_super_admin_home_shows_business_metrics(self):
        self.client.force_login(make_user("root@t.test", SUPER_ADMIN))
        response = self.client.get(reverse("dashboard:home"))
        self.assertIn("lead_stats", response.context)
        self.assertContains(response, "Qualified leads")
        self.assertContains(response, "Published blogs")

    def test_editor_home_hides_lead_metrics(self):
        self.client.force_login(make_user("e@t.test", EDITOR))
        response = self.client.get(reverse("dashboard:home"))
        self.assertNotIn("lead_stats", response.context)


class SidebarTests(TestCase):
    def test_sidebar_is_permission_filtered(self):
        root = make_user("root@t.test", SUPER_ADMIN)
        editor = make_user("e@t.test", EDITOR)
        self.assertIn("User Management", labels(build_sidebar(root)))
        self.assertIn("Roles & Permissions", labels(build_sidebar(root)))
        self.assertNotIn("User Management", labels(build_sidebar(editor)))
        self.assertNotIn("Roles & Permissions", labels(build_sidebar(editor)))

    def test_sidebar_lists_all_modules_for_super_admin(self):
        root = make_user("root@t.test", SUPER_ADMIN)
        found = labels(build_sidebar(root))
        for label in ("Dashboard", "Pages", "Homepage Builder", "Navigation", "Categories", "Content Types", "Template Builder",
                      "Lead Management", "Lead Magnets", "Media Library", "SEO Settings", "Analytics", "User Management",
                      "Roles & Permissions", "Website Settings", "Comments"):
            self.assertIn(label, found)

    def test_every_sidebar_link_returns_200_for_super_admin(self):
        root = make_user("root@t.test", SUPER_ADMIN)
        self.client.force_login(root)
        for section in build_sidebar(root):
            for item in section["items"]:
                self.assertIn(self.client.get(item["url"]).status_code, (200, 302), item["url"])

    def test_active_state(self):
        root = make_user("root@t.test", SUPER_ADMIN)
        items = {i["label"]: i for s in build_sidebar(root, "/dashboard/users/5/") for i in s["items"]}
        self.assertTrue(items["User Management"]["active"])
        self.assertFalse(items["Dashboard"]["active"])
