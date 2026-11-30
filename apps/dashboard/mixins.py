"""Access control for every dashboard view. Enforced on the server, not just by hiding links."""
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

DASHBOARD_PERMISSION = "core.view_dashboard"


def has_dashboard_access(user):
    return bool(user.is_authenticated and user.is_active and user.has_perm(DASHBOARD_PERMISSION))


class DashboardAccessMixin(LoginRequiredMixin):
    """Signed-in, active and holding core.view_dashboard."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not has_dashboard_access(request.user):
            raise PermissionDenied("Dashboard access is not enabled for this account.")
        return super().dispatch(request, *args, **kwargs)


class DashboardPermissionMixin(DashboardAccessMixin):
    """Requires every permission in `required_permissions` in addition to dashboard access."""

    required_permissions: tuple = ()

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and has_dashboard_access(request.user):
            if not request.user.has_perms(self.required_permissions):
                raise PermissionDenied("You do not have permission to open this page.")
        return super().dispatch(request, *args, **kwargs)
