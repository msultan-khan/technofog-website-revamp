from django.apps import AppConfig


class NavigationConfig(AppConfig):
    name = "apps.navigation"
    verbose_name = "Navigation"

    def ready(self):
        from django.db.models.signals import post_delete, post_save

        from .menus import invalidate

        for label in ("navigation.NavigationMenu", "navigation.NavigationItem", "pages.DynamicPage", "categories.Category",
                      "cms.ContentTypeDefinition", "cms.ContentItem"):
            post_save.connect(invalidate, sender=label, dispatch_uid=f"nav-inv-save-{label}")
            post_delete.connect(invalidate, sender=label, dispatch_uid=f"nav-inv-del-{label}")
