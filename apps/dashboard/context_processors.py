from .mixins import has_dashboard_access
from .sidebar import build_sidebar


def sidebar(request):
    path = request.path
    if not path.startswith("/dashboard/") or not has_dashboard_access(request.user):
        return {}
    return {"dashboard_sidebar": build_sidebar(request.user, path)}
