"""Rendering engine: turns a validated section configuration plus a target record into page context.

Flow (ARCHITECTURE.md 4.3): resolve target -> pick template -> load published (or, for staff preview, draft)
config -> build each enabled section's context -> enforce one H1 -> render reusable partials in one pass.
"""
import re
from dataclasses import dataclass, field

from django.db.models import Count, Q
from django.utils.safestring import mark_safe
from django.utils.text import slugify

from apps.categories.models import Category
from apps.cms.models import Comment, ContentItem, ContentTypeDefinition
from apps.cms.queries import published_items, sort_items
from apps.media_library.models import MediaAsset

from .sections import REGISTRY

BG_CLASSES = {"white": "bg-white", "light": "section-light", "primary": "section-primary", "dark": "section-dark",
              "gradient": "section-gradient", "none": ""}
SPACING = {"none": "py-0", "sm": "py-3", "md": "py-5", "lg": "py-5 py-lg-6", "xl": "py-6 py-lg-7"}
WIDTH = {"narrow": "container container-narrow", "standard": "container", "wide": "container-xl", "full": "container-fluid px-0"}
VISIBILITY = {"all": "", "desktop": "d-none d-md-block", "mobile": "d-md-none"}
ALIGN = {"left": "text-start", "center": "text-center", "right": "text-end"}


@dataclass
class RenderContext:
    request: object
    kind: str
    subject: dict
    item: ContentItem | None = None
    page: object = None
    category: Category | None = None
    content_type: ContentTypeDefinition | None = None
    page_obj: object = None
    preview: bool = False
    breadcrumbs: list = field(default_factory=list)
    jsonld: list = field(default_factory=list)
    _types: dict = field(default_factory=dict)

    def type_by_slug(self, slug):
        if not slug:
            return None
        if slug not in self._types:
            self._types[slug] = ContentTypeDefinition.objects.filter(slug=slug, is_public=True).first()
        return self._types[slug]


def subject_for_item(item):
    return {"title": item.title, "subtitle": item.subtitle, "summary": item.summary, "body": item.body,
            "image": item.featured_image, "cover": item.cover_image, "data": item.data or {}, "url": item.get_absolute_url()}


def subject_for_page(page):
    return {"title": page.title, "subtitle": page.subtitle, "summary": page.summary, "body": page.body,
            "image": page.featured_image, "cover": None, "data": {}, "url": page.get_absolute_url()}


def subject_for_listing(content_type, category=None):
    if category:
        return {"title": category.name, "subtitle": "", "summary": category.description, "body": "",
                "image": category.banner or category.image, "cover": category.banner, "data": {}, "url": category.get_absolute_url()}
    return {"title": content_type.plural_name, "subtitle": "", "summary": content_type.description, "body": "",
            "image": None, "cover": None, "data": {}, "url": content_type.get_absolute_url()}


def _media(pk):
    return MediaAsset.objects.filter(pk=pk).first() if pk else None


def _field_rows(item, key, ct):
    """Read a list or label/value custom field into rows usable by features/process/statistics."""
    if not item or not key:
        return []
    raw = item.field_value(key)
    if isinstance(raw, list):
        rows = []
        for entry in raw:
            if isinstance(entry, dict):
                rows.append({"title": entry.get("label", ""), "value": entry.get("value", ""), "label": entry.get("label", ""), "text": entry.get("value", "")})
            else:
                rows.append({"title": str(entry), "text": "", "value": "", "label": str(entry)})
        return rows
    return []


def _card_items(qs, rc, s):
    """Attach display helpers used by content cards (listing fields, primary category)."""
    items = list(qs)
    if not items:
        return []
    listing_fields = {}
    for ct_id in {i.content_type_id for i in items}:
        ct = next(i.content_type for i in items if i.content_type_id == ct_id)
        listing_fields[ct_id] = [(f.key, f.label, f.field_type) for f in ct.active_fields() if f.show_in_listing]
    for i in items:
        i.card_fields = []
        if s.get("show_fields"):
            for key, label, ftype in listing_fields.get(i.content_type_id, []):
                v = i.field_value(key)
                if v not in ("", None, [], {}):
                    i.card_fields.append({"label": label, "value": ", ".join(v) if isinstance(v, list) and all(isinstance(x, str) for x in v) else v})
    return items


def _base_items(ct):
    return published_items(ct).select_related("featured_image", "content_type", "author").prefetch_related("categories")


# ---------------------------------------------------------------- per-section builders

def b_hero(s, rc):
    heading = s["heading"] or (rc.subject.get("title") if s["use_subject_title"] else "")
    return {"heading_text": heading, "image": _media(s["image"]) if s["image_position"] != "none" else None}


def b_page_header(s, rc, bindings):
    slots = []
    for key, b in bindings.items():
        if not b["visible"] or b["element"] == "hidden":
            continue
        source = b["source"]
        value = rc.subject.get("data", {}).get(source[5:], "") if source.startswith("data.") else rc.subject.get(source, "")
        if isinstance(value, (list, dict)):
            value = ""
        if value:
            slots.append({"key": key, "element": b["element"], "value": str(value)})
    return {"slots": slots, "image": rc.subject.get("image") if s["show_image"] else None}


def b_featured_image(s, rc):
    return {"image": rc.subject.get("cover" if s["source"] == "cover" else "image")}


def b_introduction(s, rc):
    if s["source"] == "summary":
        text = rc.subject.get("summary", "")
        return {"html": "", "text": text}
    return {"html": mark_safe(s["content"]), "text": ""}


H_TAG = re.compile(r"<(h[23])>(.*?)</\1>", re.S | re.I)


def b_main_content(s, rc):
    html = rc.subject.get("body", "") or ""
    toc = []
    if s["show_toc"] and html:
        used = set()

        def add_id(m):
            tag, inner = m.group(1).lower(), m.group(2)
            text = re.sub(r"<[^>]+>", "", inner).strip()
            base = slugify(text)[:60] or "section"
            anchor, n = base, 2
            while anchor in used:
                anchor, n = f"{base}-{n}", n + 1
            used.add(anchor)
            toc.append({"level": int(tag[1]), "text": text, "anchor": anchor})
            return f'<{tag} id="{anchor}">{inner}</{tag}>'

        html = H_TAG.sub(add_id, html)
    # Body was sanitised on save (apps.core.sanitize); ids added above are slugified.
    return {"html": mark_safe(html), "toc": toc}


def b_rich_text(s, rc):
    return {"html": mark_safe(s["content"]), "text": ""}


def b_image_text(s, rc):
    return {"html": mark_safe(s["content"]), "image": _media(s["image"])}


def b_custom_fields(s, rc):
    if not rc.item:
        return {"rows": []}
    defs = {f.key: f for f in rc.item.content_type.active_fields()}
    rows = []
    for key in s["fields"]:
        f = defs.get(key)
        if not f:
            continue
        v = rc.item.field_value(key)
        if v in ("", None, [], {}):
            continue
        row = {"label": f.label, "type": f.field_type, "value": v}
        if f.field_type in ("image", "file"):
            row["asset"] = _media(v)
        if f.field_type == "rich_text":
            row["value"] = mark_safe(v)
        rows.append(row)
    return {"rows": rows}


def b_features(s, rc):
    if s["source"] == "field" and s["source_field"]:
        return {"items": _field_rows(rc.item, s["source_field"][0], rc.content_type)}
    return {"items": s["items"]}


def b_statistics(s, rc):
    if s["source"] == "field" and s["source_field"] and rc.item:
        raw = rc.item.field_value(s["source_field"][0])
        rows = [{"value": r.get("value", ""), "label": r.get("label", "")} for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []
        return {"items": rows}
    return {"items": s["items"]}


def b_testimonials(s, rc):
    ct = rc.type_by_slug(s["content_type"])
    if not ct:
        return {"items": []}
    qs = _base_items(ct)
    if s["featured_only"]:
        qs = qs.filter(is_featured=True)
    return {"items": list(sort_items(qs, "featured")[: s["limit"]])}


def b_related(s, rc):
    item = rc.item
    if not item:
        return {"items": []}
    picked = []
    if s["source"] in ("related", "related_then_category"):
        picked = list(item.related_items.filter(status="published").select_related("featured_image", "content_type")[: s["limit"]])
    if s["source"] in ("same_category", "related_then_category") and len(picked) < s["limit"]:
        cat_ids = list(item.categories.values_list("pk", flat=True))
        if cat_ids:
            more = _base_items(item.content_type).filter(categories__in=cat_ids).exclude(pk__in=[item.pk] + [p.pk for p in picked]).distinct()
            picked += list(more[: s["limit"] - len(picked)])
    if s["source"] == "same_type" or (s["source"] == "related_then_category" and not picked):
        picked += list(_base_items(item.content_type).exclude(pk__in=[item.pk] + [p.pk for p in picked])[: s["limit"] - len(picked)])
    return {"items": _card_items(picked, rc, s), "view_all_url": item.content_type.get_absolute_url()}


def b_author(s, rc):
    author = rc.item.author if rc.item else None
    return {"author": author, "profile": getattr(author, "profile", None) if author else None}


def b_publication_info(s, rc):
    item = rc.item
    return {"item": item, "categories": list(item.categories.all()) if item else [], "tags": list(item.tags.all()) if item else []}


def b_faq(s, rc):
    items = []
    if s["source"] == "static":
        items = [{"question": r.get("question", ""), "answer": r.get("answer", ""), "html": False} for r in s["items"]]
    elif s["source"] == "related" and rc.item:
        faq_type = rc.type_by_slug(s["content_type"])
        qs = rc.item.related_items.filter(status="published")
        if faq_type:
            qs = qs.filter(content_type=faq_type)
        items = [{"question": i.title, "answer": mark_safe(i.body) if i.body else i.summary, "html": bool(i.body)} for i in qs[: s["limit"]]]
    else:
        ct = rc.type_by_slug(s["content_type"])
        if ct:
            qs = sort_items(_base_items(ct), "position")
            if s["category"]:
                qs = qs.filter(categories__pk=s["category"])
            items = [{"question": i.title, "answer": mark_safe(i.body) if i.body else i.summary, "html": bool(i.body)} for i in qs[: s["limit"]]]
    if items:
        from apps.core.sanitize import plain_text

        rc.jsonld.append({
            "@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": i["question"],
                            "acceptedAnswer": {"@type": "Answer", "text": plain_text(str(i["answer"]))}} for i in items],
        })
    return {"items": items}


def b_contact_form(s, rc):
    from apps.leads.forms import build_public_form
    from apps.leads.models import LeadForm

    lead_form = LeadForm.objects.filter(slug=s["lead_form"], is_active=True).prefetch_related("fields").first()
    if not lead_form:
        return {"lead_form": None}
    source = rc.subject.get("url", rc.request.path if rc.request else "")
    initial = {}
    if rc.request is not None:
        service = rc.request.GET.get("service", "")
        if service:
            initial["service"] = service[:150]
    form = build_public_form(lead_form, initial=initial, source_path=source,
                             source_item=rc.item.pk if rc.item else None)
    return {"lead_form": lead_form, "form": form}


def b_comments(s, rc):
    from apps.core.models import SiteSettings

    site = SiteSettings.load()
    item = rc.item
    enabled = bool(item and site.comments_enabled and item.content_type.supports_comments and item.allow_comments)
    comments = []
    if item:
        comments = list(item.comments.filter(status=Comment.Status.APPROVED, parent__isnull=True)
                        .prefetch_related(_approved_replies()))
    from apps.cms.forms import PublicCommentForm

    return {"enabled": enabled, "comments": comments, "count": item.comments.filter(status="approved").count() if item else 0,
            "form": PublicCommentForm() if enabled and s["show_form"] else None, "item": item,
            "require_approval": site.comments_require_approval}


def _approved_replies():
    from django.db.models import Prefetch

    return Prefetch("replies", queryset=Comment.objects.filter(status=Comment.Status.APPROVED), to_attr="approved_replies")


def b_content_grid(s, rc):
    ct = rc.type_by_slug(s["content_type"])
    if not ct:
        return {"items": [], "content_type": None}
    qs = _base_items(ct)
    view_all = ct.get_absolute_url()
    if s.get("category"):
        cat = Category.objects.filter(pk=s["category"], content_type=ct, is_active=True).first()
        if cat:
            qs = qs.filter(categories__pk__in=cat.descendant_ids()).distinct()
            view_all = cat.get_absolute_url()
    if s["featured_only"]:
        qs = qs.filter(is_featured=True)
    qs = sort_items(qs, s["sort"])
    return {"items": _card_items(qs[: s["limit"]], rc, s), "content_type": ct, "view_all_url": view_all}


def b_featured_content(s, rc):
    ct = rc.content_type
    if not ct:
        return {"items": []}
    qs = _base_items(ct).filter(is_featured=True)
    if rc.category:
        qs = qs.filter(categories__pk__in=rc.category.descendant_ids()).distinct()
    return {"items": _card_items(qs[: s["limit"]], rc, s)}


def b_listing(s, rc):
    filters = []
    if s["show_filters"] and rc.content_type:
        parent = rc.category
        qs = Category.objects.filter(content_type=rc.content_type, is_active=True)
        filters = list(qs.filter(parent=parent) if parent else qs.filter(parent__isnull=True))
        if not filters and parent and parent.parent_id:
            filters = list(qs.filter(parent=parent.parent))
    items = _card_items(rc.page_obj.object_list, rc, s) if rc.page_obj else []
    return {"items": items, "page_obj": rc.page_obj, "filters": filters, "current_category": rc.category}


def b_subcategory_cards(s, rc):
    ct = rc.content_type
    parent = rc.category
    cats = Category.objects.filter(content_type=ct, is_active=True, parent=parent).select_related("image", "banner")
    cards = []
    for cat in cats:
        qs = _base_items(ct).filter(categories__pk__in=cat.descendant_ids()).distinct()
        total = qs.count()
        cards.append({"category": cat, "items": list(qs[: s["records_per_card"]]), "total": total})
    direct = []
    if s["show_direct_items"]:
        if parent:
            direct = list(_base_items(ct).filter(categories=parent)[:12])
        else:
            direct = list(_base_items(ct).filter(categories__isnull=True)[:12])
    return {"cards": cards, "direct_items": _card_items(direct, rc, {"show_fields": False})}


def b_category_nav(s, rc):
    types = []
    if s["scope"] == "all_types":
        type_qs = ContentTypeDefinition.objects.filter(is_public=True)
    else:
        type_qs = ContentTypeDefinition.objects.filter(pk=rc.content_type.pk) if rc.content_type else ContentTypeDefinition.objects.none()
    for ct in type_qs:
        cats = list(Category.objects.filter(content_type=ct, is_active=True, show_in_nav=True)
                    .annotate(n=Count("items", filter=Q(items__status="published"), distinct=True)).order_by("depth", "position", "name"))
        tree = _tree(cats)
        types.append({"type": ct, "tree": tree})
    current_path = rc.request.path if rc.request else ""
    return {"types": types, "current_path": current_path}


def _tree(cats):
    by_parent = {}
    for c in cats:
        by_parent.setdefault(c.parent_id, []).append(c)
    for c in cats:
        c.nav_children = by_parent.get(c.pk, [])
    roots = [c for c in cats if c.parent_id is None or c.parent_id not in {x.pk for x in cats}]
    return roots


def b_lead_magnet(s, rc):
    from apps.lead_magnets.models import LeadMagnet

    magnet = LeadMagnet.objects.filter(pk=s["lead_magnet"], status="published").select_related("cover_image").first() if s["lead_magnet"] else None
    return {"magnet": magnet}


def b_newsletter(s, rc):
    return b_contact_form(s, rc)


def b_none(s, rc):
    return {}


BUILDERS = {
    "hero": b_hero, "page_header": b_page_header, "breadcrumbs": b_none, "featured_image": b_featured_image, "introduction": b_introduction,
    "main_content": b_main_content, "rich_text": b_rich_text, "image_text": b_image_text, "custom_fields": b_custom_fields,
    "features": b_features, "benefits": b_features, "process": b_features, "statistics": b_statistics,
    "testimonials": b_testimonials, "related_content": b_related, "author": b_author, "publication_info": b_publication_info,
    "faq": b_faq, "cta": b_none, "contact_form": b_contact_form, "newsletter": b_newsletter, "social_share": b_none,
    "comments": b_comments, "content_grid": b_content_grid, "listing": b_listing, "subcategory_cards": b_subcategory_cards,
    "featured_content": b_featured_content, "category_nav": b_category_nav, "lead_magnet": b_lead_magnet,
}


EMPTY_WHEN = {
    "content_grid": "items", "featured_content": "items", "testimonials": "items", "related_content": "items", "faq": "items",
    "custom_fields": "rows", "statistics": "items", "features": "items", "benefits": "items", "process": "items",
    "lead_magnet": "magnet", "contact_form": "lead_form", "newsletter": "lead_form", "featured_image": "image",
}


def _is_empty(key, data):
    if key == "comments":
        return not data.get("enabled") and not data.get("comments")
    field_name = EMPTY_WHEN.get(key)
    return bool(field_name) and not data.get(field_name)


def render_sections(config, rc: RenderContext):
    """Build render-ready section dicts, split into main and sidebar, with exactly one H1 enforced."""
    main, sidebar = [], []
    h1_claimed = False

    def claim(el):
        nonlocal h1_claimed
        if el == "h1":
            if h1_claimed:
                return "h2"
            h1_claimed = True
        return el

    for raw in (config or {}).get("sections", []):
        if not raw.get("enabled") or raw.get("type") not in REGISTRY:
            continue
        spec = REGISTRY[raw["type"]]
        if rc.kind not in spec.kinds:
            continue
        s = dict(raw.get("settings", {}))
        bindings = {k: dict(v) for k, v in (raw.get("bindings") or {}).items()}
        builder = BUILDERS[spec.key]
        data = builder(s, rc, bindings) if spec.slots else builder(s, rc)
        if _is_empty(spec.key, data):
            continue  # data-driven sections with nothing to show render nothing, not an empty band
        heading_text = data.get("heading_text", s.get("heading", ""))
        if spec.heading and heading_text and s.get("heading_element") not in (None, "hidden"):
            s["heading_element"] = claim(s["heading_element"])
        if "slots" in data:
            for slot in data["slots"]:
                slot["element"] = claim(slot["element"])
        if spec.key == "breadcrumbs" or (spec.key == "page_header" and s.get("show_breadcrumbs")):
            data["breadcrumbs"] = rc.breadcrumbs
        section = {
            "id": raw.get("id"), "type": spec.key, "template": spec.template, "s": s, "data": data,
            "classes": " ".join(c for c in ("section", f"section-{spec.key}", BG_CLASSES.get(s.get("background"), ""),
                                            SPACING.get(s.get("spacing"), "py-5"), VISIBILITY.get(s.get("visibility"), ""),
                                            ALIGN.get(s.get("align"), "")) if c),
            "container": WIDTH.get(s.get("width"), "container"),
            "inner_classes": " ".join(c for c in (f"section-{spec.key}", BG_CLASSES.get(s.get("background"), ""),
                                                  VISIBILITY.get(s.get("visibility"), ""), ALIGN.get(s.get("align"), "")) if c),
            "tinted": s.get("background") not in ("white", "none", None),
        }
        (sidebar if s.get("placement") == "sidebar" and spec.sidebar_ok else main).append(section)
    if main and main[0]["type"] in ("page_header", "hero", "breadcrumbs"):
        main[0]["is_top"] = True
    return {"main": main, "sidebar": sidebar, "has_h1": h1_claimed}
