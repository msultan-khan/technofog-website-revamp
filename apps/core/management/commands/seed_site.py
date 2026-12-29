"""Create the initial website structure. Safe to run repeatedly: existing records are left as they are.

    python manage.py seed_site            # structure, templates, pages, menus, forms, categories, services, industries, FAQs
    python manage.py seed_site --demo     # also sample articles, a downloadable checklist and draft [Sample] case studies
"""
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.accounts.roles import sync_default_roles
from apps.categories.models import Category
from apps.cms.models import ContentFieldDefinition, ContentItem, ContentTypeDefinition
from apps.core import seed_content as C
from apps.core.models import SiteSettings, Status
from apps.lead_magnets.models import LeadMagnet
from apps.leads.models import LeadForm, LeadFormField
from apps.media_library.models import MediaAsset
from apps.navigation.models import NavigationItem, NavigationMenu
from apps.pages.models import DynamicPage
from apps.seo.models import SEOSettings
from apps.templates_manager import defaults as D
from apps.templates_manager.models import PageTemplate
from apps.templates_manager.sections import default_section as S
from apps.templates_manager.sections import validate_config


def kv(rows):
    return [{"label": a, "value": b} for a, b in rows]


def make_pdf(lines):
    """Minimal single-page PDF (Helvetica). Avoids a PDF library dependency for one generated file."""
    def esc(t):
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    y = 780
    ops = ["BT", "/F1 20 Tf", f"60 {y} Td", f"({esc(lines[0])}) Tj", "/F1 12 Tf"]
    for line in lines[1:]:
        ops.append("0 -22 Td")
        ops.append(f"({esc(line)}) Tj")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1", "replace")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, body in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
    return out.getvalue()


def make_image(width, height, primary=(0, 74, 173), accent=(59, 181, 74), seed=1):
    """Abstract brand illustration generated locally (no third-party imagery or licences)."""
    import random

    from PIL import Image, ImageDraw, ImageFilter

    rnd = random.Random(seed)
    img = Image.new("RGB", (width, height), (245, 247, 251))
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(7):
        r = rnd.randint(width // 8, width // 3)
        x, y = rnd.randint(-r // 2, width), rnd.randint(-r // 2, height)
        color = primary if rnd.random() > 0.35 else accent
        d.ellipse([x - r, y - r, x + r, y + r], fill=(*color, rnd.randint(40, 110)))
    layer = layer.filter(ImageFilter.GaussianBlur(radius=width // 30))
    img.paste(layer, (0, 0), layer)
    d2 = ImageDraw.Draw(img)
    step = max(24, width // 28)
    for gx in range(0, width, step):
        for gy in range(0, height, step):
            if rnd.random() > 0.93:
                d2.rounded_rectangle([gx + 4, gy + 4, gx + step - 4, gy + step - 4], radius=6, outline=(*primary, ), width=2)
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


class Command(BaseCommand):
    help = "Create the initial website structure (idempotent). Use --demo for sample content."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Add sample articles, a lead magnet with a PDF, and draft sample case studies.")

    @transaction.atomic
    def handle(self, *args, **opts):
        sync_default_roles()
        site = SiteSettings.load()
        SEOSettings.load()
        self.types = self.seed_types()
        self.seed_categories()
        self.templates = self.seed_templates()
        self.forms = self.seed_forms()
        images = self.seed_images()
        if not site.logo and images.get("og"):
            SEOSettings.objects.filter(pk=1).update(default_og_image=images["og"])
        self.seed_services()
        self.seed_industries()
        self.seed_faqs()
        magnet = None
        if opts["demo"]:
            magnet = self.seed_demo()
        self.pages = self.seed_pages(images, magnet)
        from apps.pages.listing_pages import ensure_services_listing_page

        ensure_services_listing_page()
        self.seed_menus()
        from apps.navigation.menus import invalidate

        invalidate()
        SiteSettings.objects.filter(pk=1).update(updated_at=timezone.now())
        from django.core.cache import cache

        cache.delete(SiteSettings.cache_key())
        cache.delete(SEOSettings.cache_key())
        self.stdout.write(self.style.SUCCESS("Website structure is ready."))

    # ------------------------------------------------------------ types and fields
    def seed_types(self):
        types = {}
        for slug, plural, singular, icon, flags, fields in C.CONTENT_TYPES:
            ct, created = ContentTypeDefinition.objects.get_or_create(
                slug=slug, defaults={"name": plural, "plural_name": plural, "singular_name": singular, "icon": icon, **flags})
            if created:
                ContentTypeDefinition.objects.filter(pk=ct.pk).update(is_system=True)
                for pos, (key, label, ftype, required, listing) in enumerate(fields):
                    ContentFieldDefinition.objects.create(content_type=ct, key=key, label=label, field_type=ftype, required=required,
                                                          show_in_listing=listing, position=pos,
                                                          choices=C.RESOURCE_TYPES if key == "resource_type" else "")
            types[slug] = ct
        return types

    def seed_categories(self):
        for slug, names in C.CATEGORIES.items():
            ct = self.types[slug]
            for pos, name in enumerate(names):
                Category.objects.get_or_create(content_type=ct, parent=None, slug=slugify(name),
                                               defaults={"name": name, "position": pos})

    # ------------------------------------------------------------ templates
    def _tpl(self, slug, name, kind, config, content_type=None, is_default=False, description=""):
        tpl, created = PageTemplate.objects.get_or_create(
            slug=slug, defaults={"name": name, "kind": kind, "content_type": content_type, "is_default": is_default, "description": description})
        if created:
            tpl.draft_config = validate_config(config, kind, None if kind != "detail" else self._sources(content_type))
            tpl.save(update_fields=["draft_config"])
            tpl.publish(None, note="Initial version")
        return tpl

    def _sources(self, ct):
        base = ["title", "subtitle", "summary"]
        if ct:
            base += [f"data.{f.key}" for f in ct.active_fields() if f.field_type in ("text", "textarea")]
        return base

    def seed_templates(self):
        t = {}
        t["homepage"] = self._tpl("homepage", "Homepage Template", "homepage", D.homepage_config(), is_default=True)
        t["page"] = self._tpl("generic-landing-page", "Generic Landing Page Template", "page", D.page_config(), is_default=True)
        t["listing"] = self._tpl("default-listing", "Default Listing Template", "listing", D.listing_config(), is_default=True)
        t["detail"] = self._tpl("default-detail", "Default Detail Template", "detail", D.detail_config(), is_default=True)
        t["landing"] = self._tpl("default-category-landing", "Default Category Landing Template", "category_landing", D.landing_config(), is_default=True)
        for slug, ct in self.types.items():
            if not ct.is_public:
                continue
            listing = self._tpl(f"{slug}-listing", f"{ct.singular_name} Listing Template", "listing", D.listing_config(slug), ct)
            detail = self._tpl(f"{slug}-detail", f"{ct.singular_name} Detail Template", "detail", D.detail_config(slug), ct)
            updates = {}
            if not ct.listing_template_id:
                updates["listing_template"] = listing
            if not ct.detail_template_id:
                updates["detail_template"] = detail
            if ct.supports_categories and slug in C.CATEGORIES and not ct.landing_template_id:
                updates["landing_template"] = self._tpl(f"{slug}-landing", f"{ct.singular_name} Category Landing Template", "category_landing",
                                                        D.landing_config(slug), ct)
            if updates:
                ContentTypeDefinition.objects.filter(pk=ct.pk).update(**updates)
        return t

    # ------------------------------------------------------------ lead forms
    def seed_forms(self):
        forms = {}
        for name, slug, purpose, title, submit, fields in C.LEAD_FORMS:
            lf, created = LeadForm.objects.get_or_create(slug=slug, defaults={"name": name, "purpose": purpose, "title": title,
                                                                              "submit_label": submit,
                                                                              "consent_required": True})
            if created:
                if purpose == "newsletter":
                    lf.success_message = "You are subscribed. Look out for our next update."
                    lf.consent_text = "I agree to receive occasional emails and can unsubscribe at any time."
                    lf.save()
                for pos, f in enumerate(fields):
                    LeadFormField.objects.create(form=lf, position=pos, **f)
            forms[slug] = lf
        return forms

    # ------------------------------------------------------------ images
    def seed_images(self):
        out = {}
        for key, title, size, seed in (("hero", "Abstract brand illustration", (1200, 960), 7), ("og", "Default social sharing image", (1200, 630), 3)):
            asset = MediaAsset.objects.filter(title=title).first()
            if not asset:
                try:
                    data = make_image(*size, seed=seed)
                except Exception:  # pragma: no cover - Pillow missing features
                    continue
                asset = MediaAsset(title=title, alt_text="", kind=MediaAsset.Kind.IMAGE, description="Generated abstract illustration.")
                asset.file.save(f"{slugify(title)}.png", ContentFile(data), save=False)
                asset.size, asset.mime_type, asset.original_name = len(data), "image/png", f"{slugify(title)}.png"
                asset.save()
                asset.build_thumbnail()
                asset.save()
            out[key] = asset
        return out

    # ------------------------------------------------------------ content
    def _item(self, ct_slug, title, slug=None, status=Status.PUBLISHED, categories=(), **fields):
        ct = self.types[ct_slug]
        slug = slug or slugify(title)[:200]
        item = ContentItem.objects.filter(content_type=ct, slug=slug).first()
        if item:
            return item, False
        item = ContentItem(content_type=ct, title=title, slug=slug, status=status, **fields)
        if status == Status.PUBLISHED:
            item.published_at = timezone.now()
        item.save()
        for name in categories:
            cat = Category.objects.filter(content_type=ct, name=name).first()
            if cat:
                item.categories.add(cat)
        return item, True

    def seed_services(self):
        for pos, (title, slug, cat, icon, summary, benefits, features) in enumerate(C.SERVICES):
            body = (f"<p>{summary}</p><p>Every engagement begins with a short discovery to confirm goals, scope and success measures. "
                    "Deliverables, assumptions and exclusions are agreed in writing before work starts.</p>")
            self._item("services", title, slug, categories=[cat] if cat else [], summary=summary, body=body, position=pos, is_featured=pos < 6,
                       data={"icon": icon, "benefits": kv(benefits), "features": kv(features), "process_steps": kv(C.STD_PROCESS), "pricing": ""})

    def seed_industries(self):
        for pos, (name, icon, summary) in enumerate(C.INDUSTRIES):
            self._item("industries", name, summary=summary, position=pos, data={"icon": icon, "challenges": []},
                       body=f"<p>{summary}</p><p>We design CRM, automation and reporting around the way businesses in this sector operate.</p>")

    def seed_faqs(self):
        for pos, (cat, q, a) in enumerate(C.FAQS):
            self._item("faqs", q, categories=[cat], body=a, position=pos)

    def seed_demo(self):
        for pos, (title, slug, cat, summary, body, takeaways) in enumerate(C.BLOG_POSTS):
            item, created = self._item("blogs", title, slug, categories=[cat], summary=summary, body=body, is_featured=pos == 0,
                                       data={"key_takeaways": takeaways})
            if created:
                ContentItem.objects.filter(pk=item.pk).update(published_at=timezone.now() - timezone.timedelta(days=pos * 6 + 1))
        for title, slug, summary, body in C.INSIGHTS:
            self._item("business-insights", title, slug, summary=summary, body=body)
        self._item("resources", "Business Automation Checklist", "business-automation-checklist", categories=["Checklists"],
                   summary="A ten-step checklist to choose and plan your first automation.",
                   body="<p>Use this checklist to identify the processes worth automating first. Download it free from the resource page.</p>",
                   data={"resource_type": "Checklist", "external_url": "/resources-download/business-automation-checklist/"})
        for title in ("[Sample] CRM implementation for a professional services firm", "[Sample] Order-to-invoice automation for a distributor"):
            self._item("case-studies", title, status=Status.DRAFT, summary="Sample case study. Replace with a real, client-approved story before publishing.",
                       data={"client_name": "Replace with client name", "industry": "Replace", "results": kv([("Replace", "with verified result")])})
        self._item("testimonials", "[Sample] Testimonial", status=Status.DRAFT,
                   data={"quote": "Replace with a real, approved client quote before publishing.", "person_name": "Client name", "person_title": "Role", "company": "Company"})
        self._item("team-members", "[Sample] Team member", status=Status.DRAFT, subtitle="Job title", summary="Short bio.")
        magnet = LeadMagnet.objects.filter(slug="business-automation-checklist").first()
        if not magnet:
            magnet = LeadMagnet(title="Business Automation Checklist", slug="business-automation-checklist", status=Status.PUBLISHED,
                                summary="Ten practical steps to find, prioritise and plan the automations that save your team the most time.",
                                benefits="How to spot automation candidates\nA simple scoring method\nOwnership and failure alerts\nHow to measure results",
                                form=self.forms["lead-magnet-download"], file_name="business-automation-checklist.pdf",
                                description="<p>Most automation projects fail because the wrong process was automated first. This checklist helps you choose well.</p>")
            magnet.file.save("checklist.pdf", ContentFile(make_pdf(C.CHECKLIST_LINES)), save=False)
            magnet.save()
        if not LeadMagnet.objects.filter(slug="free-zoho-crm-audit").exists():
            LeadMagnet.objects.create(title="Free Zoho CRM Audit", slug="free-zoho-crm-audit", status=Status.PUBLISHED,
                                      summary="A structured review of your Zoho CRM setup with prioritised recommendations.",
                                      benefits="Configuration and data quality review\nAutomation opportunities\nAdoption and reporting gaps\nPrioritised next steps",
                                      form=self.forms["zoho-crm-audit"], button_label="Request my free audit",
                                      success_title="Request received", success_message="Thank you. We will contact you within one business day to schedule your audit.")
        return magnet

    # ------------------------------------------------------------ pages and menus
    def seed_pages(self, images, magnet):
        pages = {}
        home = DynamicPage.objects.filter(is_homepage=True).first()
        if not home:
            home = DynamicPage(title="Home", is_homepage=True, status=Status.PUBLISHED, published_at=timezone.now(),
                               summary="Business systems consulting: CRM, automation, integrations and AI for growing companies.",
                               template=self.templates["homepage"], use_custom_sections=True)
            cfg = D.homepage_config()
            for sec in cfg["sections"]:
                if sec["type"] == "hero" and images.get("hero"):
                    sec["settings"]["image"] = images["hero"].pk
                if sec["type"] == "lead_magnet":
                    if magnet:
                        sec["settings"]["lead_magnet"] = magnet.pk
                    else:
                        sec["enabled"] = False
            home.save()
            home.publish_config(None, validate_config(cfg, "homepage"))
        pages["home"] = home
        for spec in C.PAGES:
            spec = dict(spec)
            custom = spec.pop("custom", None)
            page = DynamicPage.objects.filter(full_path=spec["slug"]).first()
            if not page:
                page = DynamicPage(status=Status.PUBLISHED, published_at=timezone.now(), template=self.templates["page"], **spec)
                page.save()
                if custom:
                    page.use_custom_sections = True
                    page.save(update_fields=["use_custom_sections"])
                    page.publish_config(None, validate_config(self._custom_page_config(custom), "page"))
            pages[spec["slug"]] = page
        return pages

    def _custom_page_config(self, kind):
        header = S("page_header", {"show_breadcrumbs": True})
        if kind == "contact":
            secs = [header, S("contact_form", {"heading": "Send us a message", "lead_form": "general-inquiry", "background": "white"}),
                    S("faq", {"heading": "Before you get in touch", "limit": 4, "background": "light"})]
        elif kind == "consultation":
            secs = [header, S("main_content", {}),
                    S("contact_form", {"heading": "Request your consultation", "lead_form": "consultation-request", "layout": "with_details"}),
                    S("process", {"heading": "What happens next", "background": "light", "items": [
                        {"title": "We review your request", "text": "Within one business day."},
                        {"title": "We confirm a time", "text": "By email, at your preferred date and time where possible."},
                        {"title": "30-minute call", "text": "We discuss goals, systems and options."},
                        {"title": "Clear next steps", "text": "A written summary of what we recommend."}]})]
        else:
            secs = [header, S("content_grid", {"heading": "", "content_type": "industries", "limit": 12, "sort": "position", "card_style": "compact",
                                               "show_category": False, "view_all_label": ""}),
                    S("cta", {"heading": "Not sure where your business fits?", "primary_label": "Get a Business Assessment",
                              "primary_url": "/resources-download/free-zoho-crm-audit/"})]
        for i, s in enumerate(secs):
            s["id"] = f"s{i + 1}"
        return {"sections": secs}

    def seed_menus(self):
        header, created = NavigationMenu.objects.get_or_create(location="header", defaults={"name": "Main navigation"})
        if created:
            add = lambda **kw: NavigationItem.objects.create(menu=header, **kw)  # noqa: E731
            add(link_type="content_type", content_type=self.types["services"], auto_children=True, position=1)
            add(link_type="page", page=self.pages["industries-we-serve"], label="Industries", position=2)
            add(link_type="content_type", content_type=self.types["case-studies"], position=3)
            insights = add(link_type="heading", label="Insights", position=4)
            for i, slug in enumerate(("blogs", "business-insights", "resources")):
                NavigationItem.objects.create(menu=header, parent=insights, link_type="content_type", content_type=self.types[slug], position=i)
            about = add(link_type="page", page=self.pages["about-us"], label="About", position=5)
            for i, slug in enumerate(("about-us", "our-approach", "why-choose-us", "our-expertise", "careers")):
                NavigationItem.objects.create(menu=header, parent=about, link_type="page", page=self.pages[slug], position=i)
            add(link_type="page", page=self.pages["contact"], label="Contact", position=6)
        footer, created = NavigationMenu.objects.get_or_create(location="footer", defaults={"name": "Footer"})
        if created:
            company = NavigationItem.objects.create(menu=footer, link_type="heading", label="Company", position=1)
            for i, slug in enumerate(("about-us", "our-approach", "careers", "contact")):
                NavigationItem.objects.create(menu=footer, parent=company, link_type="page", page=self.pages[slug], position=i)
            NavigationItem.objects.create(menu=footer, link_type="content_type", content_type=self.types["services"], auto_children=True, position=2)
            res = NavigationItem.objects.create(menu=footer, link_type="heading", label="Resources", position=3)
            for i, slug in enumerate(("blogs", "business-insights", "resources", "case-studies")):
                NavigationItem.objects.create(menu=footer, parent=res, link_type="content_type", content_type=self.types[slug], position=i)
        legal, created = NavigationMenu.objects.get_or_create(location="footer_secondary", defaults={"name": "Legal links"})
        if created:
            NavigationItem.objects.create(menu=legal, link_type="page", page=self.pages["privacy-policy"], position=1)
            NavigationItem.objects.create(menu=legal, link_type="page", page=self.pages["terms-and-conditions"], position=2)
            NavigationItem.objects.create(menu=legal, link_type="url", url="/sitemap.xml", label="Sitemap", position=3)
