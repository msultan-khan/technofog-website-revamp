from django.utils.text import slugify

from . import defaults as D
from .models import PageTemplate
from .sections import BINDING_SOURCES_BASE, validate_config


def binding_sources(content_type):
    """Fields a page-header slot can bind to: core text fields plus the type's short/long text custom fields."""
    sources = list(BINDING_SOURCES_BASE)
    if content_type:
        sources += [(f"data.{f.key}", f"{f.label} (custom)") for f in content_type.active_fields() if f.field_type in ("text", "textarea")]
    return sources


def _unique_slug(base):
    slug, n = base[:110], 2
    while PageTemplate.objects.filter(slug=slug).exists():
        slug, n = f"{base[:105]}-{n}", n + 1
    return slug


def create_templates_for_type(ct, user=None):
    """Give a new content type working listing/detail (and landing) templates so it renders immediately."""
    from apps.cms.models import ContentTypeDefinition

    created = {}
    sources = [k for k, _ in binding_sources(ct)]
    specs = [("listing_template", "listing", f"{ct.singular_name} Listing Template", D.listing_config(ct.slug)),
             ("detail_template", "detail", f"{ct.singular_name} Detail Template", D.detail_config(ct.slug))]
    if ct.supports_categories:
        specs.append(("landing_template", "category_landing", f"{ct.singular_name} Category Landing Template", D.landing_config(ct.slug)))
    for attr, kind, name, cfg in specs:
        if getattr(ct, f"{attr}_id"):
            continue
        tpl = PageTemplate.objects.create(name=name, slug=_unique_slug(slugify(f"{ct.slug}-{kind}")), kind=kind, content_type=ct,
                                          draft_config=validate_config(cfg, kind, sources if kind == "detail" else None))
        tpl.publish(user, note="Created with content type")
        created[attr] = tpl
    if created:
        ContentTypeDefinition.objects.filter(pk=ct.pk).update(**created)
    return created
