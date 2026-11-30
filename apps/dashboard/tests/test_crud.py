"""Dashboard save flows for the supporting modules."""
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.accounts.roles import SUPER_ADMIN
from apps.accounts.tests.factories import make_user
from apps.categories.models import Category, Tag
from apps.cms.models import ContentTypeDefinition
from apps.core.models import SiteSettings
from apps.lead_magnets.models import LeadMagnet
from apps.leads.models import LeadForm
from apps.navigation.models import NavigationItem, NavigationMenu
from apps.pages.models import DynamicPage
from apps.seo.models import SEOSettings
from apps.templates_manager.models import PageTemplate


class CrudTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_site", verbosity=0)

    def setUp(self):
        cache.clear()
        self.client.force_login(make_user("root@t.test", SUPER_ADMIN))

    def test_website_settings_apply_to_site(self):
        data = {f: getattr(SiteSettings.load(), f) for f in ("site_name", "primary_color", "secondary_color", "dark_color", "font_family",
                                                              "header_cta_label", "header_cta_url")}
        data.update(site_name="Acme Consulting", primary_color="#123456", contact_email="hello@acme.test", comments_enabled="on",
                    comments_require_approval="on", first_party_analytics="on", ga4_measurement_id="G-ABC1234567")
        r = self.client.post(reverse("core:settings"), data)
        self.assertRedirects(r, reverse("core:settings"))
        html = self.client.get("/").content.decode()
        self.assertIn("Acme Consulting", html)
        self.assertIn("--brand:#123456", html)
        self.assertIn("G-ABC1234567", html)
        bad = self.client.post(reverse("core:settings"), {**data, "ga4_measurement_id": "<script>"})
        self.assertEqual(bad.status_code, 200)

    def test_seo_settings_and_noindex_switch(self):
        seo = SEOSettings.load()
        r = self.client.post(reverse("seo:settings"), {"title_suffix": " | Acme", "default_meta_description": "Default", "robots_txt": seo.robots_txt,
                                                       "organization_type": "Organization", "sitemap_include_pages": "on"})
        self.assertRedirects(r, reverse("seo:settings"))
        self.client.logout()
        self.assertIn("User-agent: *\nDisallow: /\n", self.client.get("/robots.txt").content.decode())  # allow_indexing unchecked
        self.assertContains(self.client.get("/about-us/"), 'content="noindex, nofollow"')
        self.assertContains(self.client.get("/about-us/"), "About Us | Acme")

    def test_menu_editor(self):
        menu = NavigationMenu.objects.get(location="footer_secondary")
        items = list(menu.items.all())
        data = {"name": menu.name, "location": menu.location, "is_active": "on",
                "items-TOTAL_FORMS": str(len(items) + 1), "items-INITIAL_FORMS": str(len(items)), "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000"}
        for i, it in enumerate(items):
            data.update({f"items-{i}-id": it.pk, f"items-{i}-link_type": it.link_type, f"items-{i}-page": it.page_id or "", f"items-{i}-url": it.url,
                         f"items-{i}-label": it.label, f"items-{i}-position": it.position, f"items-{i}-is_visible": "on"})
        n = len(items)
        data.update({f"items-{n}-link_type": "url", f"items-{n}-url": "/careers/", f"items-{n}-label": "Jobs", f"items-{n}-position": 9, f"items-{n}-is_visible": "on"})
        r = self.client.post(reverse("navigation:edit", args=[menu.pk]), data)
        self.assertRedirects(r, reverse("navigation:edit", args=[menu.pk]))
        self.assertTrue(NavigationItem.objects.filter(menu=menu, label="Jobs").exists())
        self.assertIn('href="/careers/">Jobs', self.client.get("/").content.decode())
        data[f"items-{n}-url"] = "javascript:alert(1)"
        data[f"items-{n}-label"] = "Bad"
        self.assertEqual(self.client.post(reverse("navigation:edit", args=[menu.pk]), data).status_code, 200)

    def test_template_create_duplicate_delete(self):
        r = self.client.post(reverse("templates_manager:create"), {"name": "Campaign Landing", "slug": "campaign-landing", "kind": "page", "description": ""})
        tpl = PageTemplate.objects.get(slug="campaign-landing")
        self.assertRedirects(r, reverse("templates_manager:builder", args=[tpl.pk]))
        self.assertTrue(tpl.draft_config["sections"])
        self.client.post(reverse("templates_manager:duplicate", args=[tpl.pk]))
        copy = PageTemplate.objects.get(slug="campaign-landing-copy")
        self.client.post(reverse("templates_manager:delete", args=[copy.pk]))
        self.assertFalse(PageTemplate.objects.filter(pk=copy.pk).exists())
        used = PageTemplate.objects.get(slug="blogs-detail")
        self.assertEqual(self.client.post(reverse("templates_manager:delete", args=[used.pk])).status_code, 403)
        detail_no_type = self.client.post(reverse("templates_manager:create"), {"name": "X", "slug": "x", "kind": "detail"})
        self.assertEqual(detail_no_type.status_code, 200)

    def test_lead_form_editor(self):
        lf = LeadForm.objects.get(slug="newsletter")
        f = lf.fields.first()
        data = {"name": lf.name, "slug": lf.slug, "purpose": lf.purpose, "title": "", "intro": "", "submit_label": "Join", "success_message": "Done",
                "redirect_url": "", "consent_required": "on", "consent_text": lf.consent_text, "notify_emails": "", "is_active": "on",
                "fields-TOTAL_FORMS": "2", "fields-INITIAL_FORMS": "1", "fields-MIN_NUM_FORMS": "0", "fields-MAX_NUM_FORMS": "1000",
                "fields-0-id": f.pk, "fields-0-label": f.label, "fields-0-key": f.key, "fields-0-field_type": f.field_type, "fields-0-maps_to": f.maps_to,
                "fields-0-required": "on", "fields-0-width": "full", "fields-0-position": 0,
                "fields-1-label": "Interest", "fields-1-key": "interest", "fields-1-field_type": "select", "fields-1-maps_to": "", "fields-1-width": "full",
                "fields-1-position": 1, "fields-1-choices": ""}
        r = self.client.post(reverse("leads:form_edit", args=[lf.pk]), data)
        self.assertEqual(r.status_code, 200)  # select without choices is rejected
        data["fields-1-choices"] = "CRM\nAutomation"
        r = self.client.post(reverse("leads:form_edit", args=[lf.pk]), data)
        self.assertRedirects(r, reverse("leads:form_edit", args=[lf.pk]))
        self.assertEqual(lf.fields.count(), 2)
        data["redirect_url"] = "https://evil.test"
        self.assertEqual(self.client.post(reverse("leads:form_edit", args=[lf.pk]), data).status_code, 200)

    def test_lead_magnet_create_with_private_file(self):
        form = LeadForm.objects.get(slug="lead-magnet-download")
        r = self.client.post(reverse("lead_magnets:create"), {
            "title": "CRM Guide", "slug": "crm-guide", "status": "published", "summary": "A guide.", "description": "<p>x</p><script>1</script>",
            "benefits": "One\nTwo", "file": SimpleUploadedFile("guide.pdf", b"%PDF-1.4 test"), "file_name": "crm-guide.pdf", "form": form.pk,
            "button_label": "Get it", "success_title": "Ready", "success_message": "Thanks", "link_valid_hours": 24, "max_downloads": 3, "email_link": "on"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        m = LeadMagnet.objects.get(slug="crm-guide")
        self.assertNotIn("script", m.description)
        self.assertEqual(self.client.get("/resources-download/crm-guide/").status_code, 200)
        bad = self.client.post(reverse("lead_magnets:create"), {"title": "Bad", "slug": "bad", "status": "draft", "summary": "x", "form": form.pk,
                                                                "file": SimpleUploadedFile("x.exe", b"MZ"), "button_label": "x", "success_title": "x",
                                                                "success_message": "x", "link_valid_hours": 1, "max_downloads": 1})
        self.assertEqual(bad.status_code, 200)

    def test_categories_and_tags(self):
        ct = ContentTypeDefinition.objects.get(slug="blogs")
        cat = Category.objects.get(content_type=ct, slug="zoho-crm")
        r = self.client.post(reverse("categories:edit", args=["blogs", cat.pk]), {"name": "Zoho", "slug": "zoho", "description": "", "position": 0,
                                                                                  "show_in_nav": "on", "is_active": "on"})
        self.assertEqual(r.status_code, 302)
        cat.refresh_from_db()
        self.assertEqual(cat.path, "zoho")
        child = Category.objects.create(content_type=ct, parent=cat, name="Tips")
        self.assertEqual(child.path, "zoho/tips")
        self.client.post(reverse("categories:edit", args=["blogs", cat.pk]), {"name": "Zoho", "slug": "zoho-crm", "description": "", "position": 0, "is_active": "on"})
        child.refresh_from_db()
        self.assertEqual(child.path, "zoho-crm/tips")  # subtree paths follow
        r = self.client.post(reverse("categories:edit", args=["blogs", cat.pk]), {"name": "Loop", "slug": "zoho-crm", "parent": child.pk, "position": 0})
        self.assertEqual(r.status_code, 200)  # cannot nest inside its own child
        self.client.post(reverse("categories:tag_create"), {"name": "Strategy"})
        tag = Tag.objects.get(name="Strategy")
        self.client.post(reverse("categories:tag_delete", args=[tag.pk]))
        self.assertFalse(Tag.objects.filter(pk=tag.pk).exists())

    def test_page_delete_rules(self):
        home = DynamicPage.objects.get(is_homepage=True)
        self.client.post(reverse("pages:delete", args=[home.pk]))
        self.assertTrue(DynamicPage.objects.filter(pk=home.pk).exists())
        careers = DynamicPage.objects.get(slug="careers")
        self.client.post(reverse("pages:delete", args=[careers.pk]))
        self.assertFalse(DynamicPage.objects.filter(pk=careers.pk).exists())
        self.assertEqual(self.client.get("/careers/").status_code, 404)

    def test_content_type_delete_rules(self):
        blogs = ContentTypeDefinition.objects.get(slug="blogs")
        self.assertEqual(self.client.post(reverse("cms:type_delete", args=[blogs.pk])).status_code, 403)
        custom = ContentTypeDefinition.objects.create(name="Events", singular_name="Event", plural_name="Events", slug="events")
        self.client.post(reverse("cms:type_delete", args=[custom.pk]))
        self.assertFalse(ContentTypeDefinition.objects.filter(pk=custom.pk).exists())
        r = self.client.post(reverse("cms:type_create"), {"name": "Dash", "singular_name": "D", "plural_name": "Dash", "slug": "dashboard",
                                                           "icon": "x", "position": 1, "items_per_page": 10,
                                                           "fields-TOTAL_FORMS": "0", "fields-INITIAL_FORMS": "0", "fields-MIN_NUM_FORMS": "0", "fields-MAX_NUM_FORMS": "1000"})
        self.assertEqual(r.status_code, 200)  # reserved slug
