from django.conf import settings


def site(request):
    """Site settings everywhere; menus only on public pages (dashboard pages do not need them)."""
    from .models import SiteSettings

    site_settings = SiteSettings.load()
    ctx = {"SITE_NAME": site_settings.site_name or settings.SITE_NAME, "SITE_URL": settings.SITE_URL, "site": site_settings}
    path = getattr(request, "path", "")
    if not path.startswith(("/dashboard/", "/accounts/", "/django-admin/")):
        from apps.navigation.menus import build_menus

        ctx["menus"] = build_menus()
    return ctx
