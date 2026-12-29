"""Builds menu trees for the public site. Cached and invalidated whenever navigation-relevant records change."""
from django.core.cache import cache

from apps.categories.models import Category

from .models import NavigationItem, NavigationMenu

CACHE_KEY = "nav-menus-v2"


def _node(item, children):
    return {"label": item.display_label, "description": item.description, "href": item.href, "new_tab": item.open_in_new_tab,
            "icon": item.icon, "is_button": item.is_button,
            "feature_title": item.mega_feature_title, "feature_text": item.mega_feature_text,
            "feature_button_label": item.mega_feature_button_label, "feature_button_url": item.mega_feature_button_url,
            "children": children}


def build_menus():
    menus = cache.get(CACHE_KEY)
    if menus is not None:
        return menus
    menus = {}
    items = (NavigationItem.objects.filter(menu__is_active=True, is_visible=True)
             .select_related("menu", "page", "content_type", "category", "category__content_type", "item", "item__content_type")
             .order_by("position", "id"))
    by_menu = {}
    for it in items:
        if it.is_live:
            by_menu.setdefault(it.menu.location, []).append(it)
    for location, entries in by_menu.items():
        children_of = {}
        for it in entries:
            children_of.setdefault(it.parent_id, []).append(it)
        tree = []
        for it in children_of.get(None, []):
            kids = [_node(c, []) for c in children_of.get(it.pk, [])]
            if it.auto_children and it.link_type == "content_type" and it.content_type:
                for cat in Category.objects.filter(content_type=it.content_type, parent__isnull=True, is_active=True, show_in_nav=True).select_related("content_type"):
                    kids.append({"label": cat.name, "description": (cat.description or "")[:220], "href": cat.get_absolute_url(),
                                 "new_tab": False, "icon": cat.icon, "is_button": False, "feature_title": "", "feature_text": "",
                                 "feature_button_label": "", "feature_button_url": "", "children": []})
            if it.auto_children and it.link_type == "category" and it.category:
                for cat in it.category.children.filter(is_active=True, show_in_nav=True).select_related("content_type"):
                    kids.append({"label": cat.name, "description": (cat.description or "")[:220], "href": cat.get_absolute_url(),
                                 "new_tab": False, "icon": cat.icon, "is_button": False, "feature_title": "", "feature_text": "",
                                 "feature_button_label": "", "feature_button_url": "", "children": []})
            tree.append(_node(it, kids))
        menus[location] = tree
    cache.set(CACHE_KEY, menus, 600)
    return menus


def invalidate(*args, **kwargs):
    cache.delete(CACHE_KEY)
