from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.core.models import SiteSettings
from apps.core.reserved import is_reserved_slug, validate_not_reserved
from apps.media_library.models import MediaAsset
from apps.pages.models import DynamicPage
from apps.templates_manager.engine import youtube_id_from
from apps.templates_manager.sections import validate_config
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


class HeaderAndHeroVideoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_site", verbosity=0)
        cls.video = MediaAsset()
        cls.video.ingest(SimpleUploadedFile("hero.mp4", b"\x00\x00\x00\x18ftypmp42", content_type="video/mp4"))
        cls.video.save()
        home = DynamicPage.objects.get(is_homepage=True)
        cfg = home.published_config
        hero = next(s for s in cfg["sections"] if s["type"] == "hero")
        hero["settings"]["video"] = cls.video.pk
        hero["settings"]["video_overlay"] = "dark"
        hero["settings"]["full_height"] = True
        home.publish_config(None, validate_config(cfg, "homepage"))

    def test_video_is_a_media_kind(self):
        self.assertEqual(self.video.kind, "video")
        self.assertTrue(self.video.is_video)
        self.assertFalse(self.video.is_image)

    def test_header_settings_and_hero_video_render(self):
        site = SiteSettings.load()
        site.header_style = "transparent"
        site.header_background_color = "#123456"
        site.header_text_color = "#654321"
        site.header_transparent_text_color = "#FFFFFF"
        site.save()
        html = self.client.get("/").content.decode()
        self.assertIn("header-transparent", html)
        self.assertIn("has-hero-media", html)
        self.assertIn("--header-bg-rgb:18, 52, 86", html)
        self.assertIn("--header-text:#654321", html)
        self.assertIn("hero-media-video", html)
        self.assertIn(self.video.url, html)
        self.assertIn("hero-overlay-dark", html)
        self.assertNotIn("has-hero-media", self.client.get("/about-us/").content.decode())

    def test_youtube_id_parsing(self):
        self.assertEqual(youtube_id_from("https://www.youtube.com/watch?v=dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(youtube_id_from("https://youtu.be/dQw4w9WgXcQ?t=12"), "dQw4w9WgXcQ")
        self.assertEqual(youtube_id_from("https://www.youtube.com/shorts/abcDEF12345"), "abcDEF12345")
        self.assertEqual(youtube_id_from("dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(youtube_id_from("https://example.com/watch?v=abc"), "")

    def test_hero_youtube_and_direct_url_sources(self):
        home = DynamicPage.objects.get(is_homepage=True)
        cfg = home.published_config
        hero = next(s for s in cfg["sections"] if s["type"] == "hero")
        hero["settings"].update({"video_source": "youtube", "video_youtube": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "video": None})
        home.publish_config(None, validate_config(cfg, "homepage"))
        html = self.client.get("/").content.decode()
        self.assertIn("youtube-nocookie.com/embed/dQw4w9WgXcQ", html)
        self.assertIn("has-hero-media", html)
        hero["settings"].update({"video_source": "url", "video_url": "https://cdn.example.com/hero.mp4"})
        home.publish_config(None, validate_config(cfg, "homepage"))
        html = self.client.get("/").content.decode()
        self.assertIn('src="https://cdn.example.com/hero.mp4"', html)

    def test_hero_background_image_is_full_bleed(self):
        from apps.pages.models import DynamicPage
        from apps.templates_manager.sections import validate_config

        image = MediaAsset.objects.filter(kind=MediaAsset.Kind.IMAGE).first()
        self.assertIsNotNone(image)
        page = DynamicPage.objects.get(slug="services-page")
        cfg = {"schema_version": 1, "sections": [{
            "id": "hero1", "type": "hero", "enabled": True,
            "settings": {"heading": "Services hero", "image": image.pk, "image_position": "background", "full_height": True},
        }]}
        page.publish_config(None, validate_config(cfg, "page"))
        html = self.client.get("/services/").content.decode()
        self.assertIn("hero-bg", html)
        self.assertIn("hero-full-height", html)
        self.assertIn("has-hero-media", html)
        self.assertIn(image.url, html)
        self.assertIn("background-image:url(", html)
        self.assertNotIn("center/cover", html)

    def test_solid_header_color_renders(self):
        site = SiteSettings.load()
        site.header_style = "solid"
        site.header_background_color = "#F0F0F0"
        site.save()
        html = self.client.get("/").content.decode()
        self.assertIn("--header-bg-rgb:240, 240, 240", html)
        body_tag = html.split("<body", 1)[1].split(">", 1)[0]
        self.assertNotIn("header-transparent", body_tag)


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
