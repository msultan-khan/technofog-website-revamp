"""Public URL resolver: content types, categories, records and dynamic pages share one catch-all route.

Order: content type slug -> category path within it -> record slug -> dynamic page full path -> 404.
"""
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from apps.categories.models import Category
from apps.cms.models import ContentItem, ContentTypeDefinition
from apps.cms.queries import published_items, sort_items
from apps.core.models import Status
from apps.pages.models import DynamicPage
from apps.templates_manager.engine import subject_for_item, subject_for_listing, subject_for_page

from .rendering import config_for, pick_template, render_target


def _home_crumb():
    return ("Home", "/")


def type_crumbs(ct, category=None):
    crumbs = [_home_crumb(), (ct.plural_name, ct.get_absolute_url())]
    if category:
        crumbs += [(c.name, c.get_absolute_url()) for c in category.ancestors(include_self=True)]
    return crumbs


def page_crumbs(page):
    crumbs, node = [], page.parent
    while node:
        crumbs.insert(0, (node.title, node.get_absolute_url()))
        node = node.parent
    return [_home_crumb()] + crumbs + [(page.title, None)]


def _paginate(request, qs, per_page):
    paginator = Paginator(qs, max(1, per_page))
    try:
        return paginator.page(request.GET.get("page", 1))
    except PageNotAnInteger:
        raise Http404("Invalid page")
    except EmptyPage:
        raise Http404("Page out of range")


def render_listing(request, ct, category=None, preview=False, config=None, force_kind=None):
    has_children = Category.objects.filter(content_type=ct, is_active=True, parent=category).exists() if ct.supports_categories else False
    kind = force_kind or ("category_landing" if has_children else "listing")
    if config is None:
        template = pick_template(kind, content_type=ct, category=category)
        config = config_for(template, kind, ct, draft=preview)
    page_obj = None
    if kind == "listing":
        qs = published_items(ct).select_related("featured_image", "content_type", "author").prefetch_related("categories")
        if category:
            qs = qs.filter(categories__pk__in=category.descendant_ids()).distinct()
        sort = next((s["settings"].get("sort") for s in config.get("sections", []) if s.get("type") == "listing" and s.get("enabled")), "latest")
        page_obj = _paginate(request, sort_items(qs, sort), ct.items_per_page)
    crumbs = type_crumbs(ct, category)
    crumbs[-1] = (crumbs[-1][0], None)
    return render_target(request, kind=kind, config=config, subject=subject_for_listing(ct, category), breadcrumbs=crumbs,
                         category=category, content_type=ct, page_obj=page_obj, preview=preview, seo_obj=category or ct)


def render_item(request, item, preview=False, config=None):
    ct = item.content_type
    template = pick_template("detail", content_type=ct, item=item)
    config = config or config_for(template, "detail", ct, draft=preview)
    cat = item.primary_category
    crumbs = type_crumbs(ct, cat) + [(item.title, None)]
    return render_target(request, kind="detail", config=config, subject=subject_for_item(item), breadcrumbs=crumbs, item=item,
                         content_type=ct, preview=preview, seo_obj=item if ct.supports_seo else None)


def render_page(request, page, preview=False, config=None):
    from apps.pages.listing_pages import listing_content_type

    kind = "homepage" if page.is_homepage else "page"
    if config is None:
        config = page.active_config(draft=preview)
        if not config or not config.get("sections"):
            config = config_for(page.template, kind, draft=preview)
    listing_type = listing_content_type(page)
    if page.is_homepage:
        crumbs = [("Home", None)]
    elif listing_type:
        crumbs = type_crumbs(listing_type)
        crumbs[-1] = (crumbs[-1][0], None)
    else:
        crumbs = page_crumbs(page)
    return render_target(request, kind=kind, config=config, subject=subject_for_page(page), breadcrumbs=crumbs, page=page,
                         content_type=listing_type, preview=preview, seo_obj=page)


@require_GET
def homepage(request):
    page = DynamicPage.objects.filter(is_homepage=True, status=Status.PUBLISHED).select_related("featured_image", "template").first()
    if page is None:
        return render(request, "frontend/holding.html", status=200)
    return render_page(request, page)


@require_GET
def resolve(request, path):
    segments = [s for s in path.strip("/").split("/") if s]
    if not segments:
        return homepage(request)
    ct = ContentTypeDefinition.objects.filter(slug=segments[0], is_public=True).select_related("listing_page").first()
    if ct:
        rest = "/".join(segments[1:])
        if not rest:
            page = DynamicPage.objects.filter(pk=ct.listing_page_id).select_related("featured_image", "template").first() if ct.listing_page_id else None
            if page and page.is_live and (page.use_custom_sections or page.template_id):
                return render_page(request, page)
            return render_listing(request, ct)
        category = Category.objects.filter(content_type=ct, path=rest, is_active=True).select_related("parent", "banner", "image").first()
        if category:
            return render_listing(request, ct, category)
        if len(segments) == 2:
            item = (published_items(ct).filter(slug=segments[1])
                    .select_related("featured_image", "cover_image", "author", "author__profile", "content_type", "template_override").first())
            if item:
                return render_item(request, item)
        raise Http404("Not found")
    page = DynamicPage.objects.filter(full_path="/".join(segments), status=Status.PUBLISHED, is_homepage=False).select_related("template", "featured_image", "parent").first()
    if page and page.is_live:
        listing_type = page.listing_for_types.filter(is_public=True).first()
        if listing_type:
            return redirect(listing_type.get_absolute_url(), permanent=True)
        return render_page(request, page)
    raise Http404("Not found")


@require_GET
def search(request):
    from apps.seo.utils import build_seo

    q = (request.GET.get("q") or "").strip()[:100]
    results = []
    if len(q) >= 2:
        items = (published_items().filter(content_type__is_public=True)
                 .filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(body__icontains=q) | Q(subtitle__icontains=q))
                 .select_related("content_type", "featured_image").order_by("-published_at")[:60])
        pages = (DynamicPage.objects.filter(status=Status.PUBLISHED)
                 .filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(body__icontains=q))[:20])
        results = [{"title": p.title, "url": p.get_absolute_url(), "type": "Page", "excerpt": p.summary} for p in pages]
        results += [{"title": i.title, "url": i.get_absolute_url(), "type": i.content_type.singular_name, "excerpt": i.excerpt} for i in items]
    page_obj = Paginator(results, 15).get_page(request.GET.get("page"))
    seo = build_seo(request, title=f"Search: {q}" if q else "Search", noindex=True)
    return render(request, "frontend/search.html", {"q": q, "page_obj": page_obj, "total": len(results), "seo": seo,
                                                     "breadcrumbs": [("Home", "/"), ("Search", None)]})
