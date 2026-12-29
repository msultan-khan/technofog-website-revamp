import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase
from django.urls import reverse

from apps.accounts.roles import SUPER_ADMIN
from apps.accounts.tests.factories import make_user
from apps.core.models import Status
from apps.media_library.models import MediaAsset
from apps.pages.models import DynamicPage
from apps.templates_manager.engine import RenderContext, render_sections, subject_for_page
from apps.templates_manager.models import PageTemplate
from apps.templates_manager.sections import ALL_KINDS, registry_for_builder, validate_config


def widget(sid="cm", **settings):
    return {"id": sid, "type": "content_media", "enabled": True, "settings": settings}


class ContentMediaTests(TestCase):
    def setUp(self):
        self.image = MediaAsset.objects.create(kind="image", title="Team", alt_text="Our team", width=800, height=600,
                                               file=SimpleUploadedFile("team.png", b"png", content_type="image/png"))
        self.video = MediaAsset.objects.create(kind="video", title="Intro", mime_type="video/mp4",
                                               file=SimpleUploadedFile("intro.mp4", b"mp4", content_type="video/mp4"))
        self.page = DynamicPage.objects.create(title="One", slug="one", status=Status.PUBLISHED, use_custom_sections=True)

    def render(self, **settings):
        config = validate_config({"sections": [widget(**settings)]}, "page")
        rc = RenderContext(request=RequestFactory().get("/one/"), kind="page", subject=subject_for_page(self.page), page=self.page)
        sections = render_sections(config, rc)["main"]
        return render_to_string("frontend/partials/section.html", {"section": sections[0]}) if sections else ""

    def test_available_in_every_builder(self):
        for kind in ALL_KINDS:
            self.assertIn("content_media", [s["key"] for s in registry_for_builder(kind)])

    def test_full_widget(self):
        html = self.render(heading="Why us", paragraph="We help.", image=self.image.pk, media_position="left",
                           icon_list=[{"icon": "star", "text": "Fast"}, {"icon": "gear", "text": ""}],
                           padding_top=100, padding_bottom=40)
        self.assertIn('aria-labelledby="cm-heading"', html)
        self.assertIn('<h2 id="cm-heading"', html)
        self.assertIn("We help.", html)
        self.assertIn("bi-star", html)
        self.assertNotIn("bi-gear", html)
        self.assertIn('alt="Our team"', html)
        self.assertIn("--content-media-pad-top:100px;--content-media-pad-bottom:40px", html)
        self.assertLess(html.index("content-media-media"), html.index("content-media-text"))
        self.assertNotIn("content-media--single", html)

    def test_empty_fields_are_hidden(self):
        self.assertEqual(self.render(heading="  ", paragraph="", icon_list=[{"icon": "star", "text": ""}]), "")
        html = self.render(image=self.image.pk)
        self.assertIn("content-media--single", html)
        self.assertNotIn("content-media-text", html)
        html = self.render(paragraph="Only text")
        self.assertIn("content-media--single", html)
        for missing in ("content-media-heading", "content-media-list", "content-media-media"):
            self.assertNotIn(missing, html)

    def test_video_sources(self):
        html = self.render(media_type="video", video=self.video.pk, poster=self.image.pk)
        self.assertIn("<video controls", html)
        self.assertIn(f'poster="{self.image.url}"', html)
        self.assertIn('aria-label="Intro"', html)
        self.assertIn('src="https://cdn.test/a.mp4"', self.render(media_type="video_url", video_url="https://cdn.test/a.mp4"))
        html = self.render(media_type="youtube", video_youtube="https://youtu.be/dQw4w9WgXcQ", heading="Demo")
        self.assertIn('data-text-video-youtube="dQw4w9WgXcQ"', html)
        self.assertEqual(self.render(media_type="video", image=self.image.pk), "")

    def test_settings_are_independent_per_page(self):
        other = DynamicPage.objects.create(title="Two", slug="two", status=Status.PUBLISHED, use_custom_sections=True)
        self.client.force_login(make_user("root@t.test", SUPER_ADMIN))
        for page, heading in ((self.page, "First page"), (other, "Second page")):
            r = self.client.post(reverse("pages:builder_save", args=[page.pk]),
                                 json.dumps({"action": "publish", "config": {"sections": [widget(heading=heading)]}}),
                                 content_type="application/json")
            self.assertTrue(r.json()["ok"])
        self.page.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(self.page.published_config["sections"][0]["settings"]["heading"], "First page")
        self.assertEqual(other.published_config["sections"][0]["settings"]["heading"], "Second page")

    def test_template_page_can_get_its_own_sections(self):
        base = validate_config({"sections": [{"id": "keep", "type": "rich_text", "settings": {"content": "<p>Kept</p>"}}]}, "page")
        tpl = PageTemplate.objects.create(name="Shared", slug="shared", kind="page", draft_config=base, published_config=base)
        page = DynamicPage.objects.create(title="Three", slug="three", template=tpl, status=Status.PUBLISHED)
        self.client.force_login(make_user("root@t.test", SUPER_ADMIN))
        config = self.client.get(reverse("pages:builder", args=[page.pk])).context["builder_data"]["config"]
        self.assertEqual([s["id"] for s in config["sections"]], ["keep"])
        config = {"sections": config["sections"] + [widget(heading="Added")]}
        url = reverse("pages:builder_save", args=[page.pk])
        self.client.post(url, json.dumps({"action": "draft", "config": config}), content_type="application/json")
        page.refresh_from_db()
        self.assertFalse(page.use_custom_sections)
        reopened = self.client.get(reverse("pages:builder", args=[page.pk])).context["builder_data"]["config"]
        self.assertEqual([s["id"] for s in reopened["sections"]], ["keep", "cm"])
        self.client.post(url, json.dumps({"action": "publish", "config": config}), content_type="application/json")
        page.refresh_from_db()
        tpl.refresh_from_db()
        self.assertTrue(page.use_custom_sections)
        self.assertEqual([s["id"] for s in page.published_config["sections"]], ["keep", "cm"])
        self.assertEqual(tpl.published_config, base)
