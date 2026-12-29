from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase

from apps.pages.models import DynamicPage
from apps.templates_manager.engine import RenderContext, render_sections, subject_for_page
from apps.templates_manager.sections import registry_for_builder, validate_config


class HeroCtaTests(TestCase):
    def render(self, **settings):
        page = DynamicPage(title="Home", is_homepage=True)
        config = validate_config({"sections": [{"id": "h", "type": "hero", "settings": {"heading": "Hi", **settings}}]}, "homepage")
        rc = RenderContext(request=RequestFactory().get("/"), kind="homepage", subject=subject_for_page(page), page=page)
        return render_to_string("frontend/partials/section.html", {"section": render_sections(config, rc)["main"][0], "kind": "homepage"})

    def test_cta_fields_follow_the_heading(self):
        hero = next(s for s in registry_for_builder("homepage") if s["key"] == "hero")
        keys = [s["key"] for s in hero["settings"]]
        self.assertEqual(keys[keys.index("heading_element") + 1], "primary_label")

    def test_cta_text_is_editable(self):
        self.assertIn('hero-primary-cta">Book a Free Consultation <i class="bi bi-arrow-right"', self.render())
        html = self.render(primary_label="Talk to us", primary_url="/contact/", primary_icon="telephone", primary_new_tab=True)
        self.assertIn('href="/contact/"', html)
        self.assertIn('target="_blank" rel="noopener noreferrer">Talk to us <i class="bi bi-telephone"', html)
        self.assertNotIn("hero-primary-cta", self.render(primary_label=""))
