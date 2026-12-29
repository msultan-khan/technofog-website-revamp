"""One rendering path for public pages and staff previews."""
from urllib.parse import urlparse

from django.db.models import F
from django.shortcuts import render

from apps.analytics.models import PageView
from apps.cms.models import hash_ip
from apps.core.antispam import client_ip
from apps.core.models import SiteSettings
from apps.seo.utils import build_seo
from apps.templates_manager.defaults import fallback_config
from apps.templates_manager.engine import RenderContext, render_sections
from apps.templates_manager.models import PageTemplate

BOT_MARKERS = ("bot", "crawl", "spider", "slurp", "preview", "headless", "monitor", "lighthouse")


def pick_template(kind, content_type=None, category=None, item=None):
    if kind == "detail":
        if item and item.template_override_id:
            return item.template_override
        if content_type and content_type.detail_template_id:
            return content_type.detail_template
    if kind in ("listing", "category_landing"):
        if category and category.listing_template_id and category.listing_template.kind == kind:
            return category.listing_template
        attr = "listing_template" if kind == "listing" else "landing_template"
        if content_type and getattr(content_type, f"{attr}_id"):
            return getattr(content_type, attr)
    qs = PageTemplate.objects.filter(kind=kind)
    if content_type:
        match = qs.filter(content_type=content_type, is_default=True).first() or qs.filter(content_type=content_type).first()
        if match:
            return match
    return qs.filter(is_default=True, content_type__isnull=True).first() or qs.filter(is_default=True).first()


def config_for(template, kind, content_type=None, draft=False):
    if template is not None:
        cfg = template.draft_config if draft else template.published_config
        if cfg and cfg.get("sections"):
            return cfg
    return fallback_config(kind, content_type.slug if content_type else "")


def record_view(request, kind, item=None, page=None):
    site = SiteSettings.load()
    if not site.first_party_analytics or request.method != "GET":
        return
    ua = request.META.get("HTTP_USER_AGENT", "")
    if not ua or any(m in ua.lower() for m in BOT_MARKERS):
        return
    if request.user.is_authenticated and request.user.has_perm("core.view_dashboard"):
        return  # staff browsing does not inflate numbers
    ref = urlparse(request.META.get("HTTP_REFERER", "")).netloc[:200]
    host = request.get_host().split(":")[0]
    PageView.objects.create(
        path=request.path[:500], kind=kind, content_item=item, page=page, referrer_domain="" if ref.split(":")[0] == host else ref,
        visitor_hash=hash_ip(f"{client_ip(request)}|{ua}"), is_landing=not ref or ref.split(":")[0] != host,
    )
    if item is not None:
        type(item).objects.filter(pk=item.pk).update(view_count=F("view_count") + 1)


def render_target(request, *, kind, config, subject, breadcrumbs, item=None, page=None, category=None, content_type=None,
                  page_obj=None, preview=False, seo_obj=None, status=200, record=True):
    rc = RenderContext(request=request, kind=kind, subject=subject, item=item, page=page, category=category,
                       content_type=content_type, page_obj=page_obj, preview=preview, breadcrumbs=breadcrumbs)
    sections = render_sections(config, rc)
    first = sections["main"][0] if sections["main"] else None
    has_hero_media = bool(first and first["type"] == "hero" and (
        first["data"].get("video") or first["data"].get("video_url") or first["data"].get("youtube_id")
        or first["s"].get("background") in ("dark", "primary")
        or (first["data"].get("image") and first["s"].get("image_position") == "background")))
    seo = build_seo(request, obj=seo_obj, title=subject.get("title", ""), description=subject.get("summary") or subject.get("body", ""),
                    image=subject.get("image"), kind=kind, breadcrumbs=breadcrumbs, item=item, preview=preview,
                    extra_jsonld=rc.jsonld)
    if page_obj and page_obj.number > 1:
        seo["canonical"] = seo["canonical"].split("?")[0] + f"?page={page_obj.number}"
    if not preview and record:
        record_view(request, kind, item=item, page=page)
    context = {"sections": sections, "seo": seo, "subject": subject, "kind": kind, "item": item, "page": page,
               "category": category, "content_type": content_type, "preview": preview, "breadcrumbs": breadcrumbs,
               "has_hero_media": has_hero_media}
    response = render(request, "frontend/render.html", context, status=status)
    if preview:
        response["X-Robots-Tag"] = "noindex, nofollow"
        response["Cache-Control"] = "no-store"
    return response
