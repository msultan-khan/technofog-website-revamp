"""The ten mandatory acceptance scenarios from the project brief (section 21), as automated tests."""
import json
import re

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.roles import EDITOR, LEAD_MANAGER, SUPER_ADMIN
from apps.accounts.tests.factories import make_user
from apps.categories.models import Category
from apps.cms.models import ContentItem, ContentTypeDefinition
from apps.core.models import Status
from apps.dashboard.sidebar import build_sidebar
from apps.leads.models import Lead
from apps.pages.models import DynamicPage
from apps.templates_manager.models import PageTemplate


def h_tags(html, tag):
    return re.findall(rf"<{tag}[ >][^<]*", html)


class SeededTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_site", verbosity=0)

    def setUp(self):
        cache.clear()
        self.admin = make_user("root@t.test", SUPER_ADMIN, first_name="Root")
        self.client.force_login(self.admin)

    def blogs(self):
        return ContentTypeDefinition.objects.get(slug="blogs")

    def builder_save(self, tpl, config, action="publish"):
        return self.client.post(reverse("templates_manager:save", args=[tpl.pk]), data=json.dumps({"action": action, "config": config}),
                                content_type="application/json")

    def create_blog(self, title="How to Automate Business Processes", slug="how-to-automate-business-processes", category=None, **extra):
        data = {"title": title, "subtitle": "A practical guide", "slug": slug, "summary": "Short description of the article.",
                "body": "<p>Body text.</p><h2>First step</h2><p>More.</p>", "status": "published", "author": self.admin.pk,
                "assigned_editor": "", "position": 0, "allow_comments": "on", "action": "publish", "seo_title": "Automate processes",
                "meta_description": "Learn how to automate.", "tags_text": "Automation, CRM", **extra}
        if category:
            data["categories"] = [category.pk]
        return self.client.post(reverse("cms:item_create", args=["blogs"]), data)


class Scenario1NewContentType(SeededTestCase):
    def test_whitepapers_type_appears_in_sidebar_and_site(self):
        response = self.client.post(reverse("cms:type_create"), {
            "name": "Whitepapers", "singular_name": "Whitepaper", "plural_name": "Whitepapers", "slug": "whitepapers", "icon": "file-earmark-pdf",
            "description": "In-depth papers.", "position": 80, "items_per_page": 12, "supports_featured_image": "on", "supports_body": "on",
            "supports_categories": "on", "supports_seo": "on", "is_public": "on", "show_in_admin_nav": "on",
            "fields-TOTAL_FORMS": "1", "fields-INITIAL_FORMS": "0", "fields-MIN_NUM_FORMS": "0", "fields-MAX_NUM_FORMS": "1000",
            "fields-0-label": "Page count", "fields-0-key": "page_count", "fields-0-field_type": "number", "fields-0-position": "0",
            "fields-0-is_active": "on", "fields-0-show_in_listing": "on",
        })
        ct = ContentTypeDefinition.objects.get(slug="whitepapers")
        self.assertRedirects(response, reverse("cms:type_edit", args=[ct.pk]))
        labels = [i["label"] for s in build_sidebar(self.admin) for i in s["items"]]
        self.assertIn("Whitepapers", labels)
        self.assertTrue(ct.listing_template_id and ct.detail_template_id)
        self.assertEqual(self.client.get(reverse("cms:item_create", args=["whitepapers"])).status_code, 200)
        r = self.client.post(reverse("cms:item_create", args=["whitepapers"]), {
            "title": "CRM Selection Guide", "slug": "", "status": "published", "action": "publish", "position": 0, "cf_page_count": "12"})
        self.assertEqual(r.status_code, 302)
        item = ContentItem.objects.get(content_type=ct)
        self.assertEqual(item.slug, "crm-selection-guide")
        self.assertEqual(item.data["page_count"], 12.0)
        self.client.logout()
        self.assertContains(self.client.get("/whitepapers/"), "CRM Selection Guide")
        self.assertContains(self.client.get("/whitepapers/crm-selection-guide/"), "CRM Selection Guide")


class Scenario2CreateBlog(SeededTestCase):
    def test_published_blog_appears_on_site(self):
        cat = Category.objects.get(content_type=self.blogs(), slug="business-automation")
        r = self.create_blog(category=cat)
        item = ContentItem.objects.get(slug="how-to-automate-business-processes")
        self.assertRedirects(r, reverse("cms:item_edit", args=["blogs", item.pk]))
        self.assertEqual(item.status, Status.PUBLISHED)
        self.assertEqual(list(item.tags.values_list("name", flat=True)), ["Automation", "CRM"])
        self.client.logout()
        page = self.client.get("/blogs/how-to-automate-business-processes/")
        self.assertEqual(page.status_code, 200)
        html = page.content.decode()
        self.assertIn("<title>Automate processes", html)
        self.assertIn('content="Learn how to automate."', html)
        self.assertIn('"@type": "BlogPosting"', html)
        self.assertContains(self.client.get("/blogs/business-automation/"), "How to Automate Business Processes")


class Scenario3And4ConfigureTemplate(SeededTestCase):
    def detail_config(self, title_el="h1"):
        return {"sections": [
            {"id": "a", "type": "page_header", "enabled": True, "settings": {},
             "bindings": {"title": {"source": "title", "element": title_el, "visible": True},
                          "subtitle": {"source": "subtitle", "element": "h2", "visible": True},
                          "description": {"source": "summary", "element": "p", "visible": True}}},
            {"id": "b", "type": "publication_info", "enabled": True, "settings": {"show_author": True, "show_published": True}},
            {"id": "c", "type": "main_content", "enabled": True, "settings": {}},
            {"id": "d", "type": "related_content", "enabled": True, "settings": {"limit": 4, "source": "same_type", "heading": "Related blogs"}},
            {"id": "e", "type": "comments", "enabled": False, "settings": {}},
        ]}

    def test_configured_template_is_reflected_on_every_blog(self):
        for i in range(6):
            self.create_blog(title=f"Post {i}", slug=f"post-{i}")
        tpl = PageTemplate.objects.get(slug="blogs-detail")
        r = self.builder_save(tpl, self.detail_config("h1"))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["warnings"], [])
        self.client.logout()
        html = self.client.get("/blogs/post-0/").content.decode()
        self.assertEqual(len(h_tags(html, "h1")), 1)
        self.assertRegex(html, r'<h1 class="page-header-title">Post 0</h1>')
        self.assertRegex(html, r'<h2 class="page-header-subtitle">A practical guide</h2>')
        self.assertIn("bi-person", html)  # author visible
        self.assertIn("Published", html)  # publication date visible
        self.assertNotIn('id="comments"', html)  # comments hidden
        related = re.findall(r'class="content-card', html)
        self.assertEqual(len(related), 4)  # max four related blogs

        # Scenario 4: change the title to H2; every blog follows, no record edited
        self.client.force_login(self.admin)
        r = self.builder_save(tpl, self.detail_config("h2"))
        self.assertIn("No visible H1", r.json()["warnings"][0])
        self.client.logout()
        for slug in ("post-0", "post-3"):
            html = self.client.get(f"/blogs/{slug}/").content.decode()
            self.assertRegex(html, r'<h2 class="page-header-title">Post')
            self.assertIn('<h1 class="visually-hidden">', html)  # SEO safety net keeps one H1

    def test_draft_is_not_live_until_published(self):
        self.create_blog()
        tpl = PageTemplate.objects.get(slug="blogs-detail")
        self.builder_save(tpl, self.detail_config("h1"), action="publish")
        self.builder_save(tpl, self.detail_config("h3"), action="draft")
        self.client.logout()
        html = self.client.get("/blogs/how-to-automate-business-processes/").content.decode()
        self.assertIn('<h1 class="page-header-title">', html)

    def test_extra_h1_is_downgraded(self):
        cfg = self.detail_config("h1")
        cfg["sections"].insert(1, {"id": "x", "type": "rich_text", "enabled": True, "settings": {"heading": "Second", "heading_element": "h1", "content": "<p>x</p>"}})
        tpl = PageTemplate.objects.get(slug="blogs-detail")
        r = self.builder_save(tpl, cfg)
        self.assertIn("Only one is allowed", r.json()["warnings"][0])
        self.create_blog()
        self.client.logout()
        html = self.client.get("/blogs/how-to-automate-business-processes/").content.decode()
        self.assertEqual(len(h_tags(html, "h1")), 1)
        self.assertIn('<h2 class="section-title">Second</h2>', html)


class Scenario5And6Categories(SeededTestCase):
    def test_categories_cards_and_pagination(self):
        ct = self.blogs()
        zoho = Category.objects.get(content_type=ct, slug="zoho-crm")
        for i in range(15):
            self.create_blog(title=f"Zoho tip {i:02d}", slug=f"zoho-tip-{i:02d}", category=zoho)
        r = self.client.post(reverse("categories:create", args=["blogs"]), {
            "name": "Sales Pipelines", "slug": "", "parent": zoho.pk, "description": "Pipeline design", "position": 0, "show_in_nav": "on", "is_active": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Category.objects.filter(path="zoho-crm/sales-pipelines").exists())
        self.client.logout()
        landing = self.client.get("/blogs/").content.decode()
        for name in ("Zoho CRM", "Business Automation", "AI &amp; Technology"):
            self.assertIn(name, landing)
        card = landing.split("Zoho CRM</a></h2>", 1)[1].split("</article>", 1)[0]
        self.assertEqual(card.count("<li>"), 4)  # max four records per card
        self.assertIn("View all (15)", card)
        zoho_page = self.client.get("/blogs/zoho-crm/")
        self.assertEqual(zoho_page.status_code, 200)  # has a child, so it is a landing page; the child lists records
        listing = self.client.get("/blogs/zoho-crm/sales-pipelines/")
        self.assertEqual(listing.status_code, 200)
        flat = Category.objects.get(content_type=ct, slug="business-automation")
        self.client.force_login(self.admin)
        for i in range(14):
            self.create_blog(title=f"Automation {i:02d}", slug=f"automation-{i:02d}", category=flat)
        self.client.logout()
        p1 = self.client.get("/blogs/business-automation/").content.decode()
        self.assertEqual(p1.count('class="content-card'), 12)
        self.assertIn("?page=2", p1)
        p2 = self.client.get("/blogs/business-automation/?page=2").content.decode()
        self.assertEqual(p2.count('class="content-card'), 2)
        self.assertEqual(self.client.get("/blogs/business-automation/?page=9").status_code, 404)

    def test_hidden_category_not_in_nav_but_reachable_rules(self):
        ct = self.blogs()
        cat = Category.objects.get(content_type=ct, slug="zoho-crm")
        cat.show_in_nav = False
        cat.save()
        from apps.navigation.menus import build_menus

        services_like = [n for n in build_menus().get("header", []) if n["label"] == "Blogs"]
        for n in services_like:
            self.assertNotIn("Zoho CRM", [c["label"] for c in n["children"]])


class Scenario7DynamicPage(SeededTestCase):
    def test_business_mentorship_page(self):
        tpl = PageTemplate.objects.get(slug="generic-landing-page")
        r = self.client.post(reverse("pages:create"), {
            "title": "Business Mentorship", "slug": "business-mentorship", "subtitle": "For founders", "summary": "Mentoring for leaders.",
            "body": "<p>Mentorship programme details.</p>", "template": tpl.pk, "use_custom_sections": "on", "status": "draft", "position": 0,
            "action": "save"})
        page = DynamicPage.objects.get(slug="business-mentorship")
        self.assertRedirects(r, reverse("pages:builder", args=[page.pk]))
        cfg = {"sections": [
            {"id": "h", "type": "hero", "enabled": True, "settings": {"heading": "", "use_subject_title": True, "primary_label": "Apply", "primary_url": "/contact/"}},
            {"id": "m", "type": "main_content", "enabled": True, "settings": {}},
            {"id": "f", "type": "contact_form", "enabled": True, "settings": {"lead_form": "business-mentorship"}},
        ]}
        r = self.client.post(reverse("pages:builder_save", args=[page.pk]), json.dumps({"action": "publish", "config": cfg}), content_type="application/json")
        self.assertTrue(r.json()["ok"])
        self.client.logout()
        self.assertEqual(self.client.get("/business-mentorship/").status_code, 404)  # still a draft
        self.client.force_login(self.admin)
        page.refresh_from_db()
        r = self.client.post(reverse("pages:edit", args=[page.pk]), {
            "title": page.title, "slug": page.slug, "subtitle": page.subtitle, "summary": page.summary, "body": page.body,
            "template": tpl.pk, "use_custom_sections": "on", "status": "draft", "position": 0, "action": "publish"})
        self.client.logout()
        html = self.client.get("/business-mentorship/").content.decode()
        self.assertIn('<h1 class="display-hero mb-4">Business Mentorship</h1>', html)
        self.assertIn("Mentorship programme details.", html)
        self.assertIn('action="/leads/submit/business-mentorship/"', html)

    def test_reserved_and_type_slugs_rejected(self):
        tpl = PageTemplate.objects.get(slug="generic-landing-page")
        for slug in ("dashboard", "blogs", "about-us"):
            r = self.client.post(reverse("pages:create"), {"title": "X", "slug": slug, "template": tpl.pk, "status": "draft", "position": 0})
            self.assertEqual(r.status_code, 200, slug)
            self.assertFalse(DynamicPage.objects.filter(title="X").exists())


class Scenario8Permissions(SeededTestCase):
    def test_editor_can_edit_assigned_but_not_publish(self):
        editor = make_user("ed@t.test", EDITOR)
        other = ContentItem.objects.create(content_type=self.blogs(), title="Not yours", slug="not-yours", status=Status.DRAFT)
        mine = ContentItem.objects.create(content_type=self.blogs(), title="Assigned", slug="assigned", status=Status.DRAFT, assigned_editor=editor)
        self.client.force_login(editor)
        self.assertEqual(self.client.get(reverse("cms:item_edit", args=["blogs", other.pk])).status_code, 403)
        base = {"title": "Assigned (edited)", "slug": "assigned", "status": "draft", "position": 0}
        r = self.client.post(reverse("cms:item_edit", args=["blogs", mine.pk]), {**base, "action": "publish"})
        mine.refresh_from_db()
        self.assertNotEqual(mine.status, Status.PUBLISHED)
        r = self.client.post(reverse("cms:item_edit", args=["blogs", mine.pk]), {**base, "status": "published", "action": "save"})
        mine.refresh_from_db()
        self.assertNotEqual(mine.status, Status.PUBLISHED)
        r = self.client.post(reverse("cms:item_edit", args=["blogs", mine.pk]), {**base, "action": "submit"})
        self.assertEqual(r.status_code, 302)
        mine.refresh_from_db()
        self.assertEqual((mine.title, mine.status), ("Assigned (edited)", Status.PENDING))
        self.assertEqual(self.client.get(reverse("templates_manager:list")).status_code, 403)

    def test_lead_manager_manages_assigned_leads_only(self):
        lm = make_user("lm@t.test", LEAD_MANAGER)
        mine = Lead.objects.create(email="a@x.com", name="Mine", assigned_to=lm)
        theirs = Lead.objects.create(email="b@x.com", name="Theirs")
        self.client.force_login(lm)
        listing = self.client.get(reverse("leads:list")).content.decode()
        self.assertIn("Mine", listing)
        self.assertNotIn("Theirs", listing)
        self.assertEqual(self.client.get(reverse("leads:detail", args=[theirs.pk])).status_code, 404)
        r = self.client.post(reverse("leads:detail", args=[mine.pk]), {"status": "contacted", "assigned_to": "", "follow_up_at": "2030-01-01"})
        mine.refresh_from_db()
        self.assertEqual((mine.status, mine.assigned_to), ("contacted", lm))  # cannot unassign or reassign
        self.client.post(reverse("leads:detail", args=[mine.pk]), {"body": "Called, interested."})
        self.assertTrue(mine.notes.filter(body="Called, interested.").exists())
        for name, args in (("templates_manager:list", []), ("pages:list", []), ("leads:export", []), ("cms:types", [])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403, name)
        tpl = PageTemplate.objects.first()
        self.assertEqual(self.builder_save(tpl, {"sections": []}).status_code, 403)


class Scenario9LeadCapture(SeededTestCase):
    def test_consultation_request_stored_and_assignable(self):
        self.client.logout()
        page = self.client.get("/consultation/")
        self.assertContains(page, 'action="/leads/submit/consultation-request/"')
        form = page.context["sections"]["main"][2]["data"]["form"]
        data = {"full_name": "Dana Lee", "business_email": "dana@acme.test", "phone": "+1 555 0100", "company": "Acme", "job_title": "COO",
                "company_size": "11-50 employees", "service": "Other", "preferred_date": "2030-05-01", "preferred_time": "Morning",
                "challenges": "Our CRM is a mess.", "consent": "on", "ts": form["ts"].value(), "website": "", "source_path": "/consultation/"}
        r = self.client.post("/leads/submit/consultation-request/", data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertTrue(r.json()["ok"])
        lead = Lead.objects.get(email="dana@acme.test")
        self.assertEqual((lead.name, lead.company, lead.designation, lead.inquiry_type, lead.status), ("Dana Lee", "Acme", "COO", "consultation", "new"))
        self.assertEqual(lead.extra["Preferred time"], "Morning")
        self.assertTrue(lead.consent_given)
        rep = make_user("sales@t.test", LEAD_MANAGER, first_name="Sam")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("dashboard:home")), "Dana Lee")
        self.client.post(reverse("leads:detail", args=[lead.pk]), {"status": "qualified", "assigned_to": rep.pk})
        lead.refresh_from_db()
        self.assertEqual((lead.assigned_to, lead.status), (rep, "qualified"))
        self.assertTrue(lead.assignments.filter(assigned_to=rep, assigned_by=self.admin).exists())


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "s10"}})
class Scenario10Persistence(SeededTestCase):
    def test_configuration_survives_new_session(self):
        tpl = PageTemplate.objects.get(slug="blogs-detail")
        cfg = Scenario3And4ConfigureTemplate.detail_config(None, "h3")
        self.builder_save(tpl, cfg)
        cache.clear()  # nothing depends on in-memory state
        self.client.logout()
        self.client.force_login(self.admin)
        tpl = PageTemplate.objects.get(pk=tpl.pk)
        self.assertEqual(tpl.published_config["sections"][0]["bindings"]["title"]["element"], "h3")
        self.assertEqual(tpl.revisions.count(), tpl.config_version)
        builder = self.client.get(reverse("templates_manager:builder", args=[tpl.pk]))
        self.assertEqual(builder.context["builder_data"]["config"]["sections"][0]["bindings"]["title"]["element"], "h3")
