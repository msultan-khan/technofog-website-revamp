from django.conf import settings
from django.http import HttpResponse
from django.utils.xmlutils import SimplerXMLGenerator
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_GET

from apps.categories.models import Category
from apps.cms.models import ContentTypeDefinition
from apps.cms.queries import published_items
from apps.core.models import Status
from apps.lead_magnets.models import LeadMagnet
from apps.pages.models import DynamicPage

from .models import SEOSettings


def _noindex(obj):
    return "noindex" in (getattr(obj, "meta_robots", "") or "")


def sitemap_entries():
    seo = SEOSettings.load()
    entries = []
    if seo.sitemap_include_pages:
        for p in DynamicPage.objects.filter(status=Status.PUBLISHED):
            if p.is_live and not _noindex(p) and not p.listing_for_types.exists():
                entries.append((p.get_absolute_url(), p.updated_at, "1.0" if p.is_homepage else "0.7"))
    types = list(ContentTypeDefinition.objects.filter(is_public=True))
    for ct in types:
        entries.append((ct.get_absolute_url(), ct.updated_at, "0.8"))
    if seo.sitemap_include_categories:
        for c in Category.objects.filter(is_active=True, content_type__is_public=True).select_related("content_type"):
            if not _noindex(c):
                entries.append((c.get_absolute_url(), c.updated_at, "0.6"))
    if seo.sitemap_include_content:
        for i in published_items().filter(content_type__is_public=True).select_related("content_type"):
            if not _noindex(i):
                entries.append((i.get_absolute_url(), i.updated_at, "0.7"))
    if seo.sitemap_include_magnets:
        for m in LeadMagnet.objects.filter(status=Status.PUBLISHED):
            entries.append((m.get_absolute_url(), m.updated_at, "0.6"))
    return entries


@require_GET
@cache_page(60 * 15)
def sitemap(request):
    response = HttpResponse(content_type="application/xml; charset=utf-8")
    xml = SimplerXMLGenerator(response, "utf-8")
    xml.startDocument()
    xml.startElement("urlset", {"xmlns": "http://www.sitemaps.org/schemas/sitemap/0.9"})
    for path, lastmod, priority in sitemap_entries():
        xml.startElement("url", {})
        xml.addQuickElement("loc", f"{settings.SITE_URL}{path}")
        if lastmod:
            xml.addQuickElement("lastmod", lastmod.date().isoformat())
        xml.addQuickElement("priority", priority)
        xml.endElement("url")
    xml.endElement("urlset")
    xml.endDocument()
    return response


@require_GET
def robots(request):
    seo = SEOSettings.load()
    if not seo.allow_indexing:
        body = "User-agent: *\nDisallow: /\n"
    else:
        body = seo.robots_txt.strip() + f"\n\nSitemap: {settings.SITE_URL}/sitemap.xml\n"
    return HttpResponse(body, content_type="text/plain; charset=utf-8")
