"""Custom-section pages that stand in for a content type's main public URL."""
from django.utils import timezone

from apps.cms.models import ContentTypeDefinition
from apps.core.models import Status
from apps.templates_manager.defaults import fallback_config, page_config
from apps.templates_manager.sections import ConfigError, default_section as S
from apps.templates_manager.sections import validate_config

from .models import DynamicPage

SERVICES_PAGE_SLUG = "services-page"


def listing_content_type(page):
    if not page or not getattr(page, "pk", None):
        return None
    return ContentTypeDefinition.objects.filter(listing_page=page).first()


def _source_config(ct):
    template = ct.landing_template if ct.supports_categories and ct.landing_template_id else ct.listing_template
    config = None
    if template:
        config = template.published_config or template.draft_config
    if not (config or {}).get("sections"):
        kind = "category_landing" if ct.supports_categories and ct.landing_template_id else "listing"
        config = fallback_config(kind, ct.slug)
    try:
        return validate_config(config, "page")
    except ConfigError:
        fallback = page_config()
        fallback["sections"].insert(1, S("content_grid", {
            "heading": ct.plural_name, "content_type": ct.slug, "limit": 12, "sort": "position",
            "show_date": False, "show_category": True,
        }))
        fallback["sections"][1]["id"] = "s-services"
        return validate_config(fallback, "page")


def ensure_service_groups_section(page):
    """Add the reusable service-groups widget once, without replacing existing sections."""
    if page is None:
        return page
    changed = False
    for attr in ("draft_config", "published_config"):
        config = dict(getattr(page, attr) or {})
        sections = list(config.get("sections") or [])
        if any(section.get("type") == "service_groups" for section in sections):
            continue
        sections.append(S("service_groups", {
            "groups_source": "auto", "content_type": "services", "sort": "position", "limit": 12,
            "show_description": True, "show_excerpt": True, "show_uncategorized": True,
            "uncategorized_heading": "More services", "background": "dark", "spacing": "lg",
        }))
        sections[-1]["id"] = "service-groups"
        config["sections"] = sections
        setattr(page, attr, validate_config(config, "page"))
        changed = True
    if changed:
        page.save(update_fields=["draft_config", "published_config"])
    return page


def ensure_services_listing_page(user=None):
    """Create the Services listing page once and attach it to the Services content type."""
    ct = ContentTypeDefinition.objects.filter(slug="services").select_related("listing_page", "landing_template", "listing_template").first()
    if ct is None:
        return None
    if ct.listing_page_id:
        return ct.listing_page
    page = DynamicPage.objects.filter(slug=SERVICES_PAGE_SLUG, parent=None).first()
    if page is None:
        page = DynamicPage(
            title=ct.plural_name or "Services",
            slug=SERVICES_PAGE_SLUG,
            summary=ct.description,
            seo_title=ct.seo_title,
            meta_description=ct.meta_description,
            use_custom_sections=True,
            status=Status.PUBLISHED,
            published_at=timezone.now(),
            show_in_nav=False,
            created_by=user,
            updated_by=user,
        )
        page.save()
        config = _source_config(ct)
        page.draft_config = config
        page.published_config = config
        page.config_version = 1
        page.config_published_at = timezone.now()
        page.config_published_by = user
        page.save(update_fields=["draft_config", "published_config", "config_version", "config_published_at", "config_published_by"])
    elif not page.use_custom_sections:
        page.use_custom_sections = True
        page.save(update_fields=["use_custom_sections"])
    ct.listing_page = page
    ct.save(update_fields=["listing_page"])
    return ensure_case_study_columns_section(ensure_service_groups_section(page))


def ensure_case_study_columns_section(page):
    """Add the reusable case-study columns widget once, without replacing existing sections."""
    if page is None:
        return page
    changed = False
    for attr in ("draft_config", "published_config"):
        config = dict(getattr(page, attr) or {})
        sections = list(config.get("sections") or [])
        if any(section.get("type") == "case_study_columns" for section in sections):
            continue
        insert_at = next((i + 1 for i, section in enumerate(sections) if section.get("type") == "hero"), len(sections))
        sections.insert(insert_at, S("case_study_columns", {
            "heading": "", "description": "", "columns": "3", "items": [],
            "background": "dark", "spacing": "lg",
        }))
        sections[insert_at]["id"] = "case-studies"
        config["sections"] = sections
        setattr(page, attr, validate_config(config, "page"))
        changed = True
    if changed:
        page.save(update_fields=["draft_config", "published_config"])
    return page
