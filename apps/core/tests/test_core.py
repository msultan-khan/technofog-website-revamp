from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.core.reserved import is_reserved_slug, validate_not_reserved
from config.env import BASE_DIR, parse_database_url


class PublicEndpointTests(TestCase):
    def test_health(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})

    def test_holding_page_when_no_homepage(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "frontend/holding.html")
        self.assertContains(response, 'content="noindex, nofollow"')

    @override_settings(DEBUG=False)
    def test_custom_404(self):
        response = self.client.get("/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "frontend/error.html")

    def test_security_headers(self):
        response = self.client.get("/")
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_all_named_templates_render(self):
        from django.template.loader import get_template

        for name in ("errors/400.html", "errors/403.html", "errors/404.html", "errors/500.html"):
            self.assertTrue(get_template(name).render())


class ReservedSlugTests(SimpleTestCase):
    def test_reserved(self):
        for slug in ("dashboard", "Dashboard", "/admin/", "accounts/x", "sitemap.xml"):
            self.assertTrue(is_reserved_slug(slug), slug)
        for slug in ("about-us", "blogs", "dashboard-tips"):
            self.assertFalse(is_reserved_slug(slug), slug)
        with self.assertRaises(ValidationError):
            validate_not_reserved("login")


class DatabaseUrlTests(SimpleTestCase):
    def test_sqlite_relative_and_absolute(self):
        self.assertEqual(parse_database_url("sqlite:///db.sqlite3")["NAME"], str(BASE_DIR / "db.sqlite3"))
        self.assertEqual(parse_database_url("sqlite:////var/data/x.sqlite3")["NAME"], "/var/data/x.sqlite3")

    def test_postgres(self):
        cfg = parse_database_url("postgres://app:p%40ss@db.internal:6543/leadcms")
        self.assertEqual(cfg["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual((cfg["USER"], cfg["PASSWORD"], cfg["HOST"], cfg["PORT"], cfg["NAME"]), ("app", "p@ss", "db.internal", "6543", "leadcms"))

    def test_unsupported(self):
        with self.assertRaises(ValueError):
            parse_database_url("mysql://x")
