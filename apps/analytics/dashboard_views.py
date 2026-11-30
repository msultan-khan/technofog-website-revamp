from django.urls import reverse
from django.views.generic import TemplateView

from apps.dashboard.mixins import DashboardPermissionMixin
from apps.leads.models import Lead, LeadForm

from .reports import overview


class AnalyticsView(DashboardPermissionMixin, TemplateView):
    required_permissions = ("core.view_analytics",)
    template_name = "dashboard/analytics/overview.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        days = self.request.GET.get("days", "30")
        days = int(days) if days in ("7", "30", "90", "365") else 30
        data = overview(days)
        status_labels = dict(Lead.Status.choices)
        type_labels = dict(LeadForm.Purpose.choices)
        data["leads_by_status"] = [{"label": status_labels.get(r["status"], r["status"]), "n": r["n"]} for r in data["leads_by_status"]]
        data["leads_by_type"] = [{"label": type_labels.get(r["inquiry_type"], r["inquiry_type"]), "n": r["n"]} for r in data["leads_by_type"]]
        ctx.update(data=data, chart={"labels": data["labels"], "pageviews": data["pageviews"], "visitors": data["visitors"],
                                     "leads": data["leads_series"], "status": data["leads_by_status"], "types": data["leads_by_type"]},
                   breadcrumbs=[("Dashboard", reverse("dashboard:home")), ("Analytics", None)])
        return ctx
