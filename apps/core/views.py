import logging

from django.db import connection
from django.http import HttpResponseServerError, JsonResponse
from django.shortcuts import render
from django.template import loader
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger("apps.core")


@never_cache
@require_GET
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "ok", "database": "ok"})
    except Exception:  # pragma: no cover
        logger.exception("Health check database failure")
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)


def _error(request, code):
    template = "frontend/error.html" if not request.path.startswith("/dashboard/") else f"errors/{code}.html"
    try:
        return render(request, template, {"code": code}, status=code)
    except Exception:  # pragma: no cover - fall back to the static page
        return render(request, f"errors/{code}.html", status=code)


def bad_request(request, exception=None):
    return _error(request, 400)


def permission_denied(request, exception=None):
    return render(request, "errors/403.html", status=403)


def page_not_found(request, exception=None):
    return _error(request, 404)


def server_error(request):
    # No context processors: they may be what failed.
    return HttpResponseServerError(loader.get_template("errors/500.html").render())
