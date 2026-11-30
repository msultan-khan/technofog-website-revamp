"""SEO head data and Schema.org JSON-LD for every public page."""
import json

from django.conf import settings
from django.utils.html import escape
from django.utils.safestring import mark_safe

from apps.core.sanitize import plain_text


def absolute(url):
    if not url:
        return ""
    if url.startswith(("http://", "https://")):
        return url
    return f"{settings.SITE_URL}{url}"


def build_seo(request, *, obj=None, title="", description="", image=None, path=None, kind="page", breadcrumbs=None,
              item=None, preview=False, extra_jsonld=None, noindex=False):
    from apps.core.models import SiteSettings

    from .models import SEOSettings

    site, seo = SiteSettings.load(), SEOSettings.load()
    suffix = f" {seo.title_suffix.strip()}" if seo.title_suffix.strip() else f" | {site.site_name}"
    raw_title = (getattr(obj, "seo_title", "") or title or site.site_name).strip()
    full_title = raw_title if raw_title.endswith(suffix.strip(" |")) or raw_title == site.site_name else f"{raw_title}{suffix}"
    desc = (getattr(obj, "meta_description", "") or plain_text(description, 160) or seo.default_meta_description or site.tagline)[:170]
    path = path if path is not None else (request.path if request else "/")
    canonical = getattr(obj, "canonical_url", "") or absolute(path)
    robots = getattr(obj, "meta_robots", "") or "index, follow"
    if not seo.allow_indexing or preview or noindex:
        robots = "noindex, nofollow"
    og_img = getattr(obj, "og_image", None) or image or seo.default_og_image
    data = {
        "title": full_title, "description": desc, "canonical": canonical, "robots": robots,
        "og_title": getattr(obj, "og_title", "") or raw_title, "og_description": getattr(obj, "og_description", "") or desc,
        "og_image": absolute(og_img.url) if og_img else "", "og_image_alt": getattr(og_img, "alt_text", "") if og_img else "",
        "og_type": "article" if kind == "detail" and item and item.content_type.supports_author else "website",
    }
    jsonld = []
    org = {
        "@context": "https://schema.org", "@type": seo.organization_type, "name": seo.organization_name or site.site_name,
        "url": settings.SITE_URL,
    }
    if site.logo:
        org["logo"] = absolute(site.logo.url)
    same_as = [u for u in (site.linkedin_url, site.x_url, site.facebook_url, site.youtube_url, site.instagram_url) if u]
    if same_as:
        org["sameAs"] = same_as
    if site.contact_email or site.contact_phone:
        org["contactPoint"] = {"@type": "ContactPoint", "contactType": "sales",
                               **({"email": site.contact_email} if site.contact_email else {}),
                               **({"telephone": site.contact_phone} if site.contact_phone else {})}
    if kind == "homepage":
        jsonld.append(org)
        jsonld.append({"@context": "https://schema.org", "@type": "WebSite", "name": site.site_name, "url": settings.SITE_URL,
                       "potentialAction": {"@type": "SearchAction", "target": f"{settings.SITE_URL}/search/?q={{search_term_string}}",
                                           "query-input": "required name=search_term_string"}})
    if breadcrumbs and len(breadcrumbs) > 1:
        jsonld.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": label, **({"item": absolute(url)} if url else {})}
            for i, (label, url) in enumerate(breadcrumbs)]})
    if kind == "detail" and item:
        ct = item.content_type
        if ct.slug == "services":
            jsonld.append({"@context": "https://schema.org", "@type": "Service", "name": item.title, "description": plain_text(item.excerpt, 300),
                           "provider": {"@type": seo.organization_type, "name": org["name"], "url": settings.SITE_URL}, "url": canonical})
        elif ct.supports_author:
            article = {"@context": "https://schema.org", "@type": "BlogPosting" if ct.slug == "blogs" else "Article",
                       "headline": item.title[:110], "description": desc, "mainEntityOfPage": canonical,
                       "publisher": {"@type": "Organization", "name": org["name"], **({"logo": {"@type": "ImageObject", "url": org["logo"]}} if "logo" in org else {})}}
            if item.published_at:
                article["datePublished"] = item.published_at.isoformat()
            article["dateModified"] = item.updated_at.isoformat()
            if item.author:
                article["author"] = {"@type": "Person", "name": item.author.get_full_name() or item.author.get_short_name()}
            if item.featured_image:
                article["image"] = absolute(item.featured_image.url)
            jsonld.append(article)
    jsonld.extend(extra_jsonld or [])
    scripts = []
    for block in jsonld:
        payload = json.dumps(block, ensure_ascii=False).replace("</", "<\\/")  # cannot close the script tag
        scripts.append('<script type="application/ld+json">' + payload + "</script>")
    data["jsonld"] = mark_safe("\n".join(scripts))
    return data


def safe_attr(value):
    return escape(value or "")
