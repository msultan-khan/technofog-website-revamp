"""Rendering engine: turns a validated section configuration plus a target record into page context.

Flow (ARCHITECTURE.md 4.3): resolve target -> pick template -> load published (or, for staff preview, draft)
config -> build each enabled section's context -> enforce one H1 -> render reusable partials in one pass.
"""
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlparse

from django.db.models import Count, Q
from django.utils.safestring import mark_safe
from django.utils.text import slugify

from apps.categories.models import Category
from apps.cms.models import Comment, ContentItem, ContentTypeDefinition
from apps.cms.queries import published_items, sort_items
from apps.media_library.models import MediaAsset

from .sections import REGISTRY

BG_CLASSES = {"white": "bg-white", "light": "section-light", "primary": "section-primary", "dark": "section-dark", "navy": "section-dark section-navy",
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

YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{6,20}$")


def youtube_id_from(value):
    """Accept a full YouTube link (watch, youtu.be, Shorts, embed, live) or a bare video ID."""
    value = str(value or "").strip()
    if not value:
        return ""
    if YOUTUBE_ID.match(value):
        return value
    try:
        parsed = urlparse(value if "://" in value else "https://" + value)
    except ValueError:
        return ""
    host = (parsed.hostname or "").lower()
    if host == "youtu.be" or host.endswith(".youtu.be"):
        candidate = parsed.path.strip("/").split("/")[0]
    elif host == "youtube.com" or host.endswith(".youtube.com") or host == "youtube-nocookie.com" or host.endswith(".youtube-nocookie.com"):
        if parsed.path.startswith(("/embed/", "/shorts/", "/live/")):
            parts = parsed.path.strip("/").split("/")
            candidate = parts[1] if len(parts) > 1 else ""
        else:
            candidate = (parse_qs(parsed.query).get("v") or [""])[0]
    else:
        return ""
    return candidate if YOUTUBE_ID.match(candidate or "") else ""


def b_hero(s, rc):
    heading = s.get("heading") or (rc.subject.get("title") if s.get("use_subject_title") else "")
    uploaded = _media(s.get("video"))
    direct = str(s.get("video_url") or "").strip()
    if not direct.startswith(("http://", "https://", "/")):
        direct = ""
    youtube_id_source = youtube_id_from(s.get("video_youtube"))
    source = s.get("video_source") or "uploaded"
    available = {"uploaded": uploaded, "url": direct, "youtube": youtube_id_source}
    order = [source] + [k for k in ("uploaded", "youtube", "url") if k != source]
    picked = next((k for k in order if available[k]), None)
    video = uploaded if picked == "uploaded" else None
    video_url = direct if picked == "url" else ""
    youtube_id = youtube_id_source if picked == "youtube" else ""
    image = _media(s.get("image"))
    icon = re.sub(r"[^a-z0-9-]", "", str(s.get("primary_icon", "arrow-right") or "").lower())[:60].removeprefix("bi-")
    return {"heading_text": heading, "image": image, "video": video, "video_url": video_url, "youtube_id": youtube_id,
            "primary_icon": icon}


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


def b_logo_marquee(s, rc):
    rows = s.get("logos") or []
    ids = {str(row.get("image")) for row in rows if str(row.get("image") or "").isdigit()}
    assets = {str(a.pk): a for a in MediaAsset.objects.filter(pk__in=ids)}
    items = []
    for row in rows:
        image = assets.get(str(row.get("image")))
        name = str(row.get("name") or "").strip() or (image.alt_text if image else "")
        if image or name:
            items.append({"image": image, "name": name, "repeated": False})
    if items:
        originals = list(items)
        while len(items) < 8:
            items.append({**originals[len(items) % len(originals)], "repeated": True})
    return {"items": items}


def b_heading_text(s, rc):
    return {"has_content": bool(s.get("heading") or s.get("description"))}


def b_text_video(s, rc):
    selected = s.get("video_source") or "uploaded"
    settings = dict(s)
    for source, key in (("uploaded", "video"), ("url", "video_url"), ("youtube", "video_youtube")):
        if source != selected:
            settings[key] = None
    return b_hero(settings, rc)


def _padding(value, default=80):
    try:
        return max(0, min(240, int(value)))
    except (TypeError, ValueError):
        return default


def _asset(pk, kind):
    try:
        asset = _media(int(pk)) if pk else None
    except (TypeError, ValueError):
        return None
    return asset if asset and asset.kind == kind and asset.url else None


def b_content_media(s, rc):
    heading = str(s.get("heading") or "").strip()
    if s.get("heading_element") == "hidden":
        heading = ""
    paragraph = str(s.get("paragraph") or "").strip()
    icons = []
    for row in s.get("icon_list") or []:
        if not isinstance(row, dict):
            continue
        text = str(row.get("text") or "").strip()
        if not text:
            continue
        icon = re.sub(r"[^a-z0-9-]", "", str(row.get("icon") or "").lower())[:60]
        icons.append({"icon": icon.removeprefix("bi-") or "check2-circle", "text": text})

    media_type = s.get("media_type") or "image"
    image = video = None
    video_url = youtube_id = ""
    if media_type == "image":
        image = _asset(s.get("image"), "image")
    elif media_type == "video":
        video = _asset(s.get("video"), "video")
    elif media_type == "video_url":
        url = str(s.get("video_url") or "").strip()
        if url.startswith(("https://", "http://")) or (url.startswith("/") and not url.startswith("//")):
            video_url = url
    elif media_type == "youtube":
        youtube_id = youtube_id_from(s.get("video_youtube"))
    has_video = bool(video or video_url or youtube_id)
    has_media = bool(image or has_video)
    has_text = bool(heading or paragraph or icons)
    position = "left" if s.get("media_position") == "left" else "right"
    order = ("media", "text") if position == "left" else ("text", "media")
    present = {"media": has_media, "text": has_text}
    media_label = ""
    if video:
        media_label = video.alt_text or video.title
    return {
        "heading_text": heading, "paragraph": paragraph, "icons": icons,
        "image": image, "video": video, "video_url": video_url, "youtube_id": youtube_id,
        "poster": _asset(s.get("poster"), "image") if has_video else None,
        "media_label": media_label or heading or "Section video",
        "position": position, "columns": [c for c in order if present[c]],
        "has_content": has_media or has_text,
        "padding_top": _padding(s.get("padding_top")), "padding_bottom": _padding(s.get("padding_bottom")),
    }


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
    if not ct and s["content_type"] == "testimonials":
        ct = ContentTypeDefinition.objects.filter(slug="testimonials").first()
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


def b_case_study_columns(s, rc):
    rows = s.get("items") or []
    ids = {str(row.get("image")) for row in rows if str(row.get("image") or "").isdigit()}
    assets = {str(a.pk): a for a in MediaAsset.objects.filter(pk__in=ids)}
    items = []
    for row in rows:
        image = assets.get(str(row.get("image") or ""))
        text = str(row.get("text") or "").strip()
        url = str(row.get("url") or "").strip()
        if url and not url.startswith(("/", "#", "https://", "http://", "mailto:", "tel:")):
            url = ""
        if image or text:
            items.append({"image": image, "text": text, "url": url})
    return {"items": items}


def b_service_groups(s, rc):
    if s.get("groups_source") == "manual":
        from .sections import _coerce_service_groups

        rows = _coerce_service_groups(s.get("groups"), 20)
        ids = {card["image"] for g in rows for card in g["cards"] if card["image"]}
        assets = {str(a.pk): a for a in MediaAsset.objects.filter(pk__in=ids, kind="image")} if ids else {}
        groups = []
        for g in rows:
            groups.append({
                "title": g["title"], "url": g["url"],
                "description": g["description"] if s.get("show_description", True) else "",
                "items": [{**card, "icon": card["icon"] or "layers", "image": assets.get(card["image"]),
                           "text": card["text"] if s.get("show_excerpt", True) else ""} for card in g["cards"]],
            })
        return {"groups": groups}
    from django.template.defaultfilters import truncatechars

    groups = []
    for g in _auto_service_groups(s, rc):
        groups.append({**g, "items": [{
            "title": item.title, "url": item.get_absolute_url(), "image": None,
            "icon": (item.data or {}).get("icon") or "layers",
            "text": truncatechars(item.excerpt, 120) if s.get("show_excerpt", True) and item.excerpt else "",
        } for item in g["items"]]})
    return {"groups": groups}


def service_groups_snapshot(s, content_type=None):
    """The automatically generated groups in the editable widget format."""
    rc = RenderContext(request=None, kind="page", subject={}, content_type=content_type)
    groups = b_service_groups({**s, "groups_source": "auto", "show_description": True, "show_excerpt": True}, rc)["groups"]
    return [{"title": g["title"], "description": g["description"] or "", "url": g["url"] or "",
             "cards": [{"icon": str(c["icon"]), "image": "", "title": c["title"], "text": str(c["text"]), "url": c["url"]}
                       for c in g["items"]]} for g in groups]


def _auto_service_groups(s, rc):
    ct = rc.type_by_slug(s.get("content_type")) or rc.content_type
    if not ct:
        return []
    limit = s.get("limit") or 12
    groups, used = [], set()
    cats = Category.objects.filter(content_type=ct, is_active=True, parent__isnull=True).order_by("position", "name")
    for cat in cats:
        qs = sort_items(_base_items(ct).filter(categories__pk__in=cat.descendant_ids()).distinct(), s.get("sort") or "position")
        items = _card_items(qs[:limit], rc, s)
        if not items:
            continue
        used.update(item.pk for item in items)
        groups.append({
            "title": cat.name,
            "description": cat.description if s.get("show_description", True) else "",
            "url": cat.get_absolute_url(),
            "items": items,
        })
    if s.get("show_uncategorized", True):
        leftover = sort_items(_base_items(ct).exclude(pk__in=used), s.get("sort") or "position")
        items = _card_items(leftover[:limit], rc, s)
        if items:
            groups.append({
                "title": s.get("uncategorized_heading") or "More services",
                "description": "",
                "url": "",
                "items": items,
            })
    return groups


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
    "heading_text": b_heading_text,
    "content_media": b_content_media,
    "logo_marquee": b_logo_marquee,
    "text_video": b_text_video, "story_video": b_text_video, "hero": b_hero, "page_header": b_page_header, "breadcrumbs": b_none, "featured_image": b_featured_image, "introduction": b_introduction,
    "main_content": b_main_content, "rich_text": b_rich_text, "image_text": b_image_text, "custom_fields": b_custom_fields,
    "features": b_features, "benefits": b_features, "process": b_features, "statistics": b_statistics,
    "testimonials": b_testimonials, "related_content": b_related, "author": b_author, "publication_info": b_publication_info,
    "faq": b_faq, "cta": b_none, "contact_form": b_contact_form, "newsletter": b_newsletter, "social_share": b_none,
    "comments": b_comments, "content_grid": b_content_grid, "listing": b_listing, "service_groups": b_service_groups,
    "case_study_columns": b_case_study_columns,
    "subcategory_cards": b_subcategory_cards,
    "featured_content": b_featured_content, "category_nav": b_category_nav, "lead_magnet": b_lead_magnet,
}


EMPTY_WHEN = {
    "heading_text": "has_content",
    "content_media": "has_content",
    "logo_marquee": "items",
    "content_grid": "items", "featured_content": "items", "testimonials": "items", "related_content": "items", "faq": "items",
    "service_groups": "groups", "case_study_columns": "items",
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
        if spec.key == "service_groups":
            s.setdefault("groups_source", "auto")
        for setting in spec.all_settings():
            s.setdefault(setting.key, setting.default)
        bindings = {k: dict(v) for k, v in (raw.get("bindings") or {}).items()}
        builder = BUILDERS[spec.key]
        data = builder(s, rc, bindings) if spec.slots else builder(s, rc)
        if _is_empty(spec.key, data):
            continue  # data-driven sections with nothing to show render nothing, not an empty band
        heading_text = data.get("heading_text", s.get("heading", ""))
        if (spec.heading or spec.key == "content_media") and heading_text and s.get("heading_element") not in (None, "hidden"):
            s["heading_element"] = claim(s["heading_element"])
        if "slots" in data:
            for slot in data["slots"]:
                slot["element"] = claim(slot["element"])
        if spec.key == "breadcrumbs" or (spec.key == "page_header" and s.get("show_breadcrumbs")):
            data["breadcrumbs"] = rc.breadcrumbs
        hero_video_classes = ""
        hero_bg_style = ""
        has_hero_video = bool(spec.key == "hero" and (data.get("video") or data.get("video_url") or data.get("youtube_id")))
        has_hero_bg = bool(spec.key == "hero" and data.get("image") and s.get("image_position") == "background" and not has_hero_video)
        if has_hero_video:
            hero_video_classes = "section-hero-video" + (" hero-full-height" if s.get("full_height", True) else "")
        elif has_hero_bg:
            image = data["image"]
            hero_video_classes = "hero-bg" + (" hero-full-height" if s.get("full_height", True) else " hero-image-height")
            hero_bg_style = f"background-image:url('{image.url}')"
            if image.width and image.height:
                hero_bg_style += f";--hero-image-ratio:{image.width}/{image.height}"
        colors = {}
        for name in ("background", "text", "accent", "card"):
            value = str(s.get("widget_" + name) or "")
            if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                colors[name] = value
        widget_classes = " ".join("widget-custom-" + name for name in colors)
        widget_style = ";".join(f"--widget-{name}:{value}" for name, value in colors.items())
        if "accent" in colors:
            accent = colors["accent"].lstrip("#")
            rgb = ",".join(str(int(accent[i:i + 2], 16)) for i in (0, 2, 4))
            widget_style += f";--widget-accent-rgb:{rgb}"
        if hero_bg_style:
            widget_style = f"{hero_bg_style};{widget_style}" if widget_style else hero_bg_style
        section = {
            "widget_classes": widget_classes, "widget_style": widget_style,
            "id": raw.get("id"), "type": spec.key, "template": spec.template, "s": s, "data": data,
            "classes": " ".join(c for c in ("section", f"section-{spec.key}", BG_CLASSES.get(s.get("background"), ""),
                                            SPACING.get(s.get("spacing"), "py-5"), VISIBILITY.get(s.get("visibility"), ""),
                                            ALIGN.get(s.get("align"), ""), hero_video_classes) if c),
            "container": WIDTH.get(s.get("width"), "container"),
            "inner_classes": " ".join(c for c in (f"section-{spec.key}", BG_CLASSES.get(s.get("background"), ""),
                                                  VISIBILITY.get(s.get("visibility"), ""), ALIGN.get(s.get("align"), "")) if c),
            "tinted": s.get("background") not in ("white", "none", None),
            "labelledby": f"{raw.get('id')}-heading" if spec.key == "content_media" and heading_text else "",
        }
        (sidebar if s.get("placement") == "sidebar" and spec.sidebar_ok else main).append(section)
    if main and main[0]["type"] in ("page_header", "hero", "breadcrumbs"):
        main[0]["is_top"] = True
    return {"main": main, "sidebar": sidebar, "has_h1": h1_claimed}

