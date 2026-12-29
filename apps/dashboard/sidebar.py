"""Permission-aware sidebar. Content types are added dynamically under Content Management, so a type created in the
Content Type Builder appears here immediately (acceptance scenario 1). Every item is permission-checked."""
from dataclasses import dataclass, field

from django.urls import NoReverseMatch, reverse


@dataclass(frozen=True)
class Item:
    label: str
    icon: str
    url_name: str
    perms: tuple = ()
    any_perms: tuple = ()
    args: tuple = ()
    badge_key: str = ""


@dataclass(frozen=True)
class Section:
    label: str
    items: tuple = field(default_factory=tuple)
    dynamic: str = ""


SIDEBAR = (
    Section("", (Item("Dashboard", "speedometer2", "dashboard:home"),)),
    Section("Website Management", (
        Item("Pages", "file-earmark-richtext", "pages:list", ("pages.view_dynamicpage",)),
        Item("Homepage Builder", "house-gear", "pages:homepage", ("pages.change_dynamicpage",)),
        Item("Services Page", "grid", "pages:services_page", ("pages.change_dynamicpage",)),
        Item("Navigation", "menu-button-wide", "navigation:list", ("core.manage_navigation",)),
    )),
    Section("Content Management", dynamic="content_types"),
    Section("Structure", (
        Item("Review Queue", "hourglass-split", "cms:review", ("core.review_content",), badge_key="pending_review"),
        Item("Comments", "chat-left-text", "cms:comments", ("core.moderate_comments",), badge_key="pending_comments"),
        Item("Categories", "diagram-3", "categories:index", ("categories.view_category",)),
        Item("Tags", "tags", "categories:tags", ("categories.view_tag",)),
        Item("Content Types", "boxes", "cms:types", ("core.manage_content_types",)),
        Item("Template Builder", "layout-wtf", "templates_manager:list", ("core.manage_templates",)),
    )),
    Section("Leads", (
        Item("Lead Management", "person-lines-fill", "leads:list", any_perms=("core.manage_leads", "core.manage_assigned_leads"), badge_key="new_leads"),
        Item("Lead Forms", "ui-checks", "leads:forms", ("core.manage_lead_forms",)),
        Item("Lead Magnets", "gift", "lead_magnets:list", ("core.manage_lead_forms",)),
    )),
    Section("Assets and Insights", (
        Item("Media Library", "images", "media_library:list", ("media_library.view_mediaasset",)),
        Item("SEO Settings", "search", "seo:settings", ("core.manage_seo",)),
        Item("Analytics", "bar-chart-line", "analytics:overview", ("core.view_analytics",)),
    )),
    Section("Administration", (
        Item("User Management", "people", "manage:user_list", ("core.manage_users",)),
        Item("Roles & Permissions", "shield-lock", "manage:role_list", ("core.manage_roles",)),
        Item("Website Settings", "gear", "core:settings", ("core.manage_settings",)),
    )),
)


def _badges(user):
    from apps.cms.models import Comment, ContentItem

    badges = {}
    if user.has_perm("core.review_content"):
        badges["pending_review"] = ContentItem.objects.filter(status="pending").count()
    if user.has_perm("core.moderate_comments"):
        badges["pending_comments"] = Comment.objects.filter(status="pending").count()
    if user.has_perm("core.manage_leads") or user.has_perm("core.manage_assigned_leads"):
        from apps.leads.dashboard_views import visible_leads

        badges["new_leads"] = visible_leads(user).filter(status="new").count()
    return badges


def _content_type_items(user):
    if not user.has_perm("cms.view_contentitem"):
        return []
    from apps.cms.models import ContentTypeDefinition

    return [Item(ct.plural_name, ct.icon or "file-earmark-text", "cms:items", args=(ct.slug,))
            for ct in ContentTypeDefinition.objects.filter(show_in_admin_nav=True).order_by("position", "plural_name")]


def build_sidebar(user, current_path=""):
    sections = []
    badges = _badges(user)
    home = reverse("dashboard:home")
    best = ""
    for section in SIDEBAR:
        items = _content_type_items(user) if section.dynamic == "content_types" else section.items
        visible = []
        for item in items:
            if item.perms and not user.has_perms(item.perms):
                continue
            if item.any_perms and not any(user.has_perm(p) for p in item.any_perms):
                continue
            try:
                url = reverse(item.url_name, args=item.args)
            except NoReverseMatch:
                continue
            if url != home and current_path.startswith(url) and len(url) > len(best):
                best = url
            visible.append({"label": item.label, "icon": item.icon, "url": url, "badge": badges.get(item.badge_key, 0)})
        if visible:
            sections.append({"label": section.label, "items": visible})
    active = best or (home if current_path == home else "")
    for section in sections:
        for item in section["items"]:
            item["active"] = item["url"] == active
    return sections
