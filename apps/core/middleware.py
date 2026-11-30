from django.shortcuts import render

EXEMPT = ("/dashboard/", "/accounts/", "/static/", "/media/", "/health/", "/django-admin/")


class MaintenanceModeMiddleware:
    """When maintenance mode is on, visitors get a 503 page; signed-in dashboard users still see the site."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith(EXEMPT):
            from .models import SiteSettings

            if SiteSettings.load().maintenance_mode:
                user = getattr(request, "user", None)
                if not (user and user.is_authenticated and user.has_perm("core.view_dashboard")):
                    response = render(request, "frontend/maintenance.html", status=503)
                    response["Retry-After"] = "3600"
                    return response
        return self.get_response(request)
