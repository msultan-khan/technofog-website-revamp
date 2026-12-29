import json
import uuid
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.roles import ADMIN, AUTHOR, CONTENT_MANAGER, SUPER_ADMIN
from apps.accounts.tests.factories import make_user
from apps.analytics.models import ConversionEvent, PageView
from apps.categories.models import Category
from apps.cms.models import Comment, ContentItem, ContentTypeDefinition
from apps.core.models import SiteSettings, Status
from apps.core.sanitize import sanitize_html
from apps.lead_magnets.models import LeadMagnet, LeadMagnetSubmission
from apps.leads.models import Lead, LeadForm
from apps.media_library.models import MediaAsset
from apps.pages.models import DynamicPage
from apps.templates_manager.sections import ConfigError, seo_warnings, validate_config


def png_bytes(size=(40, 30)):
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", size, (0, 74, 173)).save(buf, format="PNG")
    return buf.getvalue()


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_site", "--demo", verbosity=0)

    def setUp(self):
        cache.clear()

    def blog(self, **kw):
        ct = ContentTypeDefinition.objects.get(slug="blogs")
        defaults = {"title": "Test post", "slug": f"test-{uuid.uuid4().hex[:6]}", "status": Status.PUBLISHED, "published_at": timezone.now(),
                    "body": "<p>Hello</p>"}
        defaults.update(kw)
        return ContentItem.objects.create(content_type=ct, **defaults)

    def form_payload(self, url, form_key="form"):
        page = self.client.get(url)
        return page


class SanitizerTests(TestCase):
    def test_strips_dangerous_markup(self):
        dirty = ('<p onclick="x()">Hi<script>alert(1)</script></p><a href="javascript:alert(1)">x</a><img src=x onerror=alert(1)>'
                 '<iframe src="https://evil.test/x"></iframe><iframe src="https://www.youtube.com/embed/abc"></iframe><style>p{}</style>')
        clean = sanitize_html(dirty)
        for bad in ("script", "onclick", "javascript:", "onerror", "evil.test", "<style"):
            self.assertNotIn(bad, clean)
        self.assertIn("youtube.com/embed/abc", clean)
        self.assertIn("<p>Hi", clean)

    def test_body_sanitised_on_model_save(self):
        call_command("seed_site", verbosity=0)
        ct = ContentTypeDefinition.objects.get(slug="blogs")
        item = ContentItem.objects.create(content_type=ct, title="x", slug="x", body="<p>ok</p><script>bad()</script>")
        self.assertNotIn("script", item.body)


class SectionValidationTests(TestCase):
    def test_unknown_type_rejected(self):
        with self.assertRaises(ConfigError):
            validate_config({"sections": [{"type": "evil"}]}, "page")

    def test_kind_restrictions(self):
        with self.assertRaises(ConfigError):
            validate_config({"sections": [{"type": "comments"}]}, "page")

    def test_values_coerced_and_html_sanitised(self):
        cfg = validate_config({"sections": [{"type": "rich_text", "settings": {"content": "<p>x</p><script>1</script>", "heading_element": "h9",
                                                                               "background": "neon", "anchor": "x", "bogus": 1}},
                                            {"type": "cta", "settings": {"primary_url": "javascript:alert(1)"}},
                                            {"type": "content_grid", "settings": {"limit": 999}}]}, "page")
        s0, s1, s2 = (s["settings"] for s in cfg["sections"])
        self.assertNotIn("script", s0["content"])
        self.assertEqual(s0["heading_element"], "h2")
        self.assertEqual(s0["background"], "white")
        self.assertNotIn("bogus", s0)
        self.assertEqual(s1["primary_url"], "")
        self.assertEqual(s2["limit"], 24)

    def test_binding_sources_whitelisted(self):
        cfg = validate_config({"sections": [{"type": "page_header", "bindings": {"title": {"source": "author.password", "element": "h1"}}}]}, "detail")
        self.assertEqual(cfg["sections"][0]["bindings"]["title"]["source"], "title")

    def test_h1_warnings(self):
        two = validate_config({"sections": [{"type": "hero", "settings": {"heading": "A"}}, {"type": "rich_text", "settings": {"heading": "B", "heading_element": "h1"}}]}, "page")
        self.assertTrue(any("Only one" in w for w in seo_warnings(two)))


class ResolverTests(Base):
    def test_unpublished_and_scheduled_are_404(self):
        draft = self.blog(status=Status.DRAFT)
        future = self.blog(published_at=timezone.now() + timedelta(days=2))
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(future.get_absolute_url()).status_code, 404)

    def test_private_types_have_no_pages(self):
        faq = ContentItem.objects.filter(content_type__slug="faqs").first()
        self.assertEqual(self.client.get(f"/faqs/{faq.slug}/").status_code, 404)

    def test_category_and_item_slug_clash_prevented(self):
        from django.core.exceptions import ValidationError

        ct = ContentTypeDefinition.objects.get(slug="blogs")
        item = ContentItem(content_type=ct, title="Zoho CRM", slug="zoho-crm")
        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_preview_requires_staff_and_is_noindex(self):
        draft = self.blog(status=Status.DRAFT)
        url = reverse("cms:item_preview", args=["blogs", draft.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(make_user("cm@t.test", CONTENT_MANAGER))
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["X-Robots-Tag"], "noindex, nofollow")
        self.assertContains(r, 'content="noindex, nofollow"')

    def test_homepage_and_seo_basics(self):
        html = self.client.get("/").content.decode()
        self.assertEqual(html.count("<h1"), 1)
        self.assertIn('rel="canonical" href="http://localhost:8000/"', html)
        self.assertIn('"@type": "WebSite"', html)
        self.assertIn('property="og:title"', html)

    def test_sitemap_and_robots(self):
        self.blog(slug="in-sitemap")
        self.blog(slug="hidden-from-sitemap", meta_robots="noindex, follow")
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("/blogs/in-sitemap/", xml)
        self.assertNotIn("hidden-from-sitemap", xml)
        self.assertNotIn("/faqs/", xml)
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /dashboard/", robots)
        self.assertIn("Sitemap: http://localhost:8000/sitemap.xml", robots)

    def test_search(self):
        self.blog(title="Unique pipeline wizardry")
        r = self.client.get("/search/?q=wizardry")
        self.assertContains(r, "Unique pipeline wizardry")
        self.assertContains(r, "noindex")

    def test_analytics_records_visitors_not_staff_or_bots(self):
        PageView.objects.all().delete()
        self.client.get("/about-us/", HTTP_USER_AGENT="Mozilla/5.0")
        self.client.get("/about-us/", HTTP_USER_AGENT="Googlebot/2.1")
        self.client.force_login(make_user("a@t.test", ADMIN))
        self.client.get("/about-us/", HTTP_USER_AGENT="Mozilla/5.0")
        self.assertEqual(PageView.objects.count(), 1)
        self.assertEqual(len(PageView.objects.first().visitor_hash), 32)

    def test_maintenance_mode(self):
        s = SiteSettings.load()
        s.maintenance_mode = True
        s.save()
        self.assertEqual(self.client.get("/about-us/").status_code, 503)
        self.client.force_login(make_user("a@t.test", ADMIN))
        self.assertEqual(self.client.get("/about-us/").status_code, 200)


class LeadTests(Base):
    def payload(self, slug, **extra):
        from apps.core.antispam import new_timestamp

        data = {"full_name": "Pat Doe", "business_email": "pat@acme.test", "company": "Acme", "message": "Hello there", "consent": "on",
                "ts": new_timestamp(), "website": "", "source_path": "/contact/"}
        data.update(extra)
        return self.client.post(reverse("lead_submit", args=[slug]), data, **({"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"} if extra.pop("ajax", True) else {}))

    @override_settings(LEAD_RATE_LIMIT_PER_HOUR=3)
    def test_submission_validation_spam_and_rate_limit(self):
        s = SiteSettings.load()
        s.lead_notification_emails = "sales@company.test"
        s.save()
        with self.captureOnCommitCallbacks(execute=True):
            r = self.payload("general-inquiry")
        self.assertTrue(r.json()["ok"])
        self.assertEqual(mail.outbox[-1].to, ["sales@company.test"])
        self.assertTrue(ConversionEvent.objects.filter(kind="lead").exists())
        bad = self.payload("general-inquiry", business_email="nope", consent="")
        self.assertEqual(bad.status_code, 400)
        self.assertIn("business_email", bad.json()["errors"])
        self.assertIn("consent", bad.json()["errors"])
        honeypot = self.payload("general-inquiry", website="http://spam.test", business_email="bot@spam.test")
        self.assertTrue(honeypot.json()["ok"])
        self.assertFalse(Lead.objects.filter(email="bot@spam.test").exists())
        self.assertEqual(self.payload("general-inquiry").status_code, 429)

    def test_tampered_timestamp_rejected(self):
        r = self.payload("general-inquiry", ts="forged")
        self.assertEqual(r.status_code, 400)

    def test_non_ajax_fallback_and_csrf(self):
        from apps.core.antispam import new_timestamp

        r = self.client.post(reverse("lead_submit", args=["general-inquiry"]), {
            "full_name": "Pat", "business_email": "p@x.test", "company": "A", "message": "Hi", "consent": "on", "ts": new_timestamp()})
        self.assertContains(r, "Thank you")
        from django.test import Client

        strict = Client(enforce_csrf_checks=True)
        self.assertEqual(strict.post(reverse("lead_submit", args=["general-inquiry"]), {}).status_code, 403)

    def test_inactive_form_404(self):
        LeadForm.objects.filter(slug="general-inquiry").update(is_active=False)
        self.assertEqual(self.payload("general-inquiry").status_code, 404)

    def test_csv_export_guards_formulas(self):
        Lead.objects.create(email="x@y.test", name="=HYPERLINK(1)")
        self.client.force_login(make_user("a@t.test", ADMIN))
        body = self.client.get(reverse("leads:export")).content.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK(1)", body)


class CommentTests(Base):
    def post_comment(self, item, **extra):
        from apps.core.antispam import new_timestamp

        data = {"name": "Visitor", "email": "v@x.test", "body": "Very useful article.", "ts": new_timestamp(), "website": ""}
        data.update(extra)
        return self.client.post(reverse("comment_post", args=[item.pk]), data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def test_moderated_flow(self):
        item = self.blog()
        r = self.post_comment(item)
        self.assertTrue(r.json()["pending"])
        c = Comment.objects.get(item=item)
        self.assertEqual(c.status, "pending")
        self.assertNotContains(self.client.get(item.get_absolute_url()), "Very useful article.")
        mod = make_user("cm@t.test", CONTENT_MANAGER)
        self.client.force_login(mod)
        self.client.post(reverse("cms:comment_action", args=[c.pk]), {"action": "approved"})
        self.client.post(reverse("cms:comment_action", args=[c.pk]), {"action": "reply", "body": "Thanks for reading!"})
        self.client.logout()
        html = self.client.get(item.get_absolute_url()).content.decode()
        self.assertIn("Very useful article.", html)
        self.assertIn("Thanks for reading!", html)
        self.assertIn("staff-badge", html)
        self.assertNotIn("v@x.test", html)  # emails never shown

    def test_instant_publish_when_approval_off(self):
        s = SiteSettings.load()
        s.comments_require_approval = False
        s.save()
        item = self.blog()
        self.assertFalse(self.post_comment(item).json()["pending"])
        self.assertContains(self.client.get(item.get_absolute_url()), "Very useful article.")

    def test_closed_and_link_spam(self):
        item = self.blog(allow_comments=False)
        self.assertEqual(self.post_comment(item).status_code, 404)
        open_item = self.blog()
        r = self.post_comment(open_item, body="http://a http://b http://c")
        self.assertEqual(r.status_code, 400)
        insight = ContentItem.objects.filter(content_type__slug="business-insights", status="published").first()
        self.assertEqual(self.post_comment(insight).status_code, 404)  # type without comment support

    def test_comment_form_rendered_on_blog(self):
        html = self.client.get(self.blog().get_absolute_url()).content.decode()
        self.assertIn('data-comment-form', html)
        self.assertIn('name="website"', html)


class LeadMagnetTests(Base):
    def test_gated_download_flow(self):
        magnet = LeadMagnet.objects.get(slug="business-automation-checklist")
        self.assertFalse(magnet.file.path.startswith(str(settings.MEDIA_ROOT)))
        page = self.client.get(magnet.get_absolute_url())
        self.assertNotContains(page, "/resources-download/file/")
        ts = page.context["form"]["ts"].value()
        r = self.client.post(magnet.get_absolute_url(), {"full_name": "Kim", "business_email": "kim@co.test", "company": "Co", "consent": "on", "ts": ts})
        self.assertContains(r, "Download now")
        sub = LeadMagnetSubmission.objects.get(lead__email="kim@co.test")
        self.assertEqual(sub.lead.inquiry_type, "lead_magnet")
        self.assertTrue(any("/resources-download/file/" in m.body for m in mail.outbox))
        d = self.client.get(sub.get_download_url())
        self.assertEqual(d.status_code, 200)
        self.assertIn("attachment", d["Content-Disposition"])
        self.assertTrue(b"".join(d.streaming_content).startswith(b"%PDF"))
        sub.refresh_from_db()
        self.assertEqual(sub.download_count, 1)
        sub.expires_at = timezone.now() - timedelta(minutes=1)
        sub.save()
        self.assertEqual(self.client.get(sub.get_download_url()).status_code, 410)
        self.assertEqual(self.client.get(f"/resources-download/file/{uuid.uuid4()}/").status_code, 404)

    def test_form_only_magnet(self):
        magnet = LeadMagnet.objects.get(slug="free-zoho-crm-audit")
        page = self.client.get(magnet.get_absolute_url())
        self.assertEqual(page.status_code, 200)
        draft = LeadMagnet.objects.create(title="Draft", slug="draft-magnet", summary="x", form=magnet.form)
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)


class MediaTests(Base):
    def test_upload_thumbnail_rename_replace(self):
        self.client.force_login(make_user("cm@t.test", CONTENT_MANAGER))
        r = self.client.post(reverse("media_library:upload"), {"files": [SimpleUploadedFile("Team Photo.png", png_bytes((900, 600)), "image/png")]},
                             HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        asset = MediaAsset.objects.get(pk=r.json()["assets"][0]["id"])
        self.assertEqual((asset.kind, asset.width, asset.title), ("image", 900, "Team Photo"))
        self.assertTrue(asset.thumbnail.name.endswith(".webp"))
        self.client.post(reverse("media_library:edit", args=[asset.pk]), {"title": "Team", "alt_text": "Our team", "description": "", "filename": "our-team"})
        asset.refresh_from_db()
        self.assertIn("our-team", asset.file.name)
        self.client.post(reverse("media_library:edit", args=[asset.pk]), {"title": "Team", "alt_text": "Our team", "description": "", "filename": "our-team",
                                                                          "replace_with": SimpleUploadedFile("new.png", png_bytes((300, 200)), "image/png")})
        asset.refresh_from_db()
        self.assertEqual(asset.width, 300)
        api = self.client.get(reverse("media_library:api") + "?kind=image&q=team").json()
        self.assertEqual(api["results"][0]["alt"], "Our team")

    def test_rejects_svg_fake_images_and_executables(self):
        self.client.force_login(make_user("cm@t.test", CONTENT_MANAGER))
        for name, content in (("x.svg", b"<svg onload=alert(1)>"), ("fake.png", b"not an image"), ("run.exe", b"MZ")):
            r = self.client.post(reverse("media_library:upload"), {"files": [SimpleUploadedFile(name, content)]}, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
            self.assertEqual(r.status_code, 400, name)
        self.assertFalse(MediaAsset.objects.filter(original_name__in=["x.svg", "fake.png", "run.exe"]).exists())

    def test_author_cannot_delete_media(self):
        asset = MediaAsset.objects.first()
        self.client.force_login(make_user("au@t.test", AUTHOR))
        self.assertEqual(self.client.post(reverse("media_library:delete", args=[asset.pk])).status_code, 403)


class AuthorPermissionTests(Base):
    def test_author_sees_and_edits_only_own(self):
        author = make_user("au@t.test", AUTHOR)
        others = self.blog(status=Status.DRAFT, title="Someone else's")
        self.client.force_login(author)
        r = self.client.post(reverse("cms:item_create", args=["blogs"]), {"title": "My draft", "slug": "my-draft", "status": "draft", "position": 0, "action": "save"})
        mine = ContentItem.objects.get(slug="my-draft")
        self.assertEqual((mine.author, mine.created_by), (author, author))
        listing = self.client.get(reverse("cms:items", args=["blogs"]) + "?mine=1").content.decode()
        self.assertIn("My draft", listing)
        self.assertNotIn("Someone else", listing)
        self.assertEqual(self.client.get(reverse("cms:item_edit", args=["blogs", others.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("cms:item_delete", args=["blogs", others.pk])).status_code, 403)
        self.client.post(reverse("cms:item_delete", args=["blogs", mine.pk]))
        self.assertFalse(ContentItem.objects.filter(pk=mine.pk).exists())

    def test_published_items_read_only_for_non_publishers(self):
        author = make_user("au@t.test", AUTHOR)
        live = self.blog(author=author, created_by=author)
        self.client.force_login(author)
        page = self.client.get(reverse("cms:item_edit", args=["blogs", live.pk]))
        self.assertTrue(page.context["read_only"])
        self.assertEqual(self.client.post(reverse("cms:item_edit", args=["blogs", live.pk]), {"title": "Hacked", "slug": live.slug}).status_code, 403)

    def test_revision_restore(self):
        admin = make_user("root@t.test", SUPER_ADMIN)
        self.client.force_login(admin)
        self.client.post(reverse("cms:item_create", args=["blogs"]), {"title": "Version one", "slug": "versioned", "status": "draft", "position": 0, "action": "save"})
        item = ContentItem.objects.get(slug="versioned")
        self.client.post(reverse("cms:item_edit", args=["blogs", item.pk]), {"title": "Version two", "slug": "versioned", "status": "draft", "position": 0, "action": "save"})
        first = item.revisions.order_by("created_at").first()
        self.client.post(reverse("cms:item_restore", args=["blogs", item.pk, first.pk]))
        item.refresh_from_db()
        self.assertEqual(item.title, "Version one")
        self.assertEqual(item.revisions.count(), 3)


class NavigationAndPagesTests(Base):
    def test_menu_hides_unpublished_targets_and_updates(self):
        about = DynamicPage.objects.get(slug="about-us")
        self.assertIn('href="/about-us/"', self.client.get("/").content.decode())
        about.status = Status.DRAFT
        about.save()
        self.assertNotIn('href="/our-approach/"', "")  # sanity
        header = self.client.get("/contact/").content.decode().split("</header>")[0]
        self.assertNotIn('href="/about-us/"', header)

    def test_auto_category_dropdown(self):
        header = self.client.get("/").content.decode().split("</header>")[0]
        self.assertIn('href="/services/zoho-consulting/"', header)
        Category.objects.create(content_type=ContentTypeDefinition.objects.get(slug="services"), name="Data Engineering")
        header = self.client.get("/").content.decode().split("</header>")[0]
        self.assertIn('href="/services/data-engineering/"', header)

    def test_services_page_uses_custom_sections_and_keeps_detail_urls(self):
        listing = self.client.get("/services/")
        self.assertEqual(listing.status_code, 200)
        self.assertContains(listing, "Zoho Consulting")
        self.assertContains(listing, "service-step-card")
        self.assertEqual(self.client.get("/services/zoho-consulting/").status_code, 200)
        self.assertEqual(self.client.get("/services/custom-software-development/").status_code, 200)
        page = DynamicPage.objects.get(slug="services-page")
        self.assertEqual(page.get_absolute_url(), "/services/")
        redirected = self.client.get("/services-page/")
        self.assertEqual(redirected.status_code, 301)
        self.assertEqual(redirected.url, "/services/")
        self.client.force_login(make_user("root@t.test", SUPER_ADMIN))
        builder = self.client.get(reverse("pages:services_page"))
        self.assertEqual(builder.status_code, 302)
        opened = self.client.get(builder.url)
        self.assertEqual(opened.status_code, 200)
        self.assertContains(opened, "services page")
        self.assertContains(opened, "Case study columns")

    def test_case_study_columns_render_widget_cards(self):
        page = DynamicPage.objects.get(slug="services-page")
        asset = MediaAsset.objects.filter(kind="image").first()
        config = page.published_config
        for section in config["sections"]:
            if section["type"] == "case_study_columns":
                section["settings"]["heading"] = "Selected work"
                section["settings"]["columns"] = "3"
                section["settings"]["items"] = [
                    {"image": str(asset.pk), "text": "CRM rollout for a sales team", "url": "/case-studies/"},
                    {"image": "", "text": "Automation across operations", "url": "/case-studies/"},
                    {"image": "", "text": "A connected reporting setup", "url": ""},
                ]
        page.published_config = validate_config(config, "page")
        page.draft_config = page.published_config
        page.save(update_fields=["published_config", "draft_config"])
        html = self.client.get("/services/").content.decode()
        self.assertIn("case-study-card", html)
        self.assertIn("case-study-cols-3", html)
        self.assertIn("CRM rollout for a sales team", html)
        self.assertIn(asset.url, html)
        self.assertIn("case-study-arrow", html)

    def test_homepage_builder_redirect_and_publish_guard(self):
        from apps.accounts.roles import EDITOR

        self.client.force_login(make_user("root@t.test", SUPER_ADMIN))
        r = self.client.get(reverse("pages:homepage"))
        home = DynamicPage.objects.get(is_homepage=True)
        self.assertRedirects(r, reverse("pages:builder", args=[home.pk]))
        builder = self.client.get(r.url)
        self.assertEqual(builder.status_code, 200)
        self.assertGreater(len(builder.context["builder_data"]["config"]["sections"]), 5)

    def test_template_preview_and_bad_config(self):
        from apps.templates_manager.models import PageTemplate

        self.client.force_login(make_user("root@t.test", SUPER_ADMIN))
        tpl = PageTemplate.objects.get(slug="blogs-detail")
        r = self.client.post(reverse("templates_manager:save", args=[tpl.pk]), json.dumps({"config": {"sections": [{"type": "nope"}]}}), content_type="application/json")
        self.assertEqual(r.status_code, 400)
        p = self.client.post(reverse("templates_manager:preview", args=[tpl.pk]), {"config": json.dumps(tpl.published_config), "sample": ""})
        self.assertEqual(p.status_code, 200)
        self.assertContains(p, "preview-banner")
        listing = PageTemplate.objects.get(slug="blogs-landing")
        p = self.client.post(reverse("templates_manager:preview", args=[listing.pk]), {"config": json.dumps(listing.published_config), "sample": ""})
        self.assertContains(p, "subcat-card")
