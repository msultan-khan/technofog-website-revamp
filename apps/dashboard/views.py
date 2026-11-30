from datetime import timedelta

from django.db.models import Count
from django.utils import timezone
from django.views.generic import TemplateView

from apps.analytics.reports import day_series
from apps.categories.models import Category
from apps.cms.models import Comment, ContentItem, ContentTypeDefinition
from apps.core.models import Status
from apps.leads.dashboard_views import STATUS_BADGES, visible_leads
from apps.leads.models import Lead
from apps.pages.models import DynamicPage

from .mixins import DashboardAccessMixin


class DashboardHomeView(DashboardAccessMixin, TemplateView):
    template_name = "dashboard/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        ctx["breadcrumbs"] = [("Dashboard", None)]
        ctx["my_roles"] = user.groups.select_related("role_profile").order_by("name")
        published = ContentItem.objects.filter(status=Status.PUBLISHED)
        counts = dict(published.values_list("content_type__slug").annotate(n=Count("id")))
        ctx["content_stats"] = [
            {"label": "Website pages", "value": DynamicPage.objects.filter(status=Status.PUBLISHED).count(), "icon": "file-earmark-richtext"},
            {"label": "Published blogs", "value": counts.get("blogs", 0), "icon": "journal-text"},
            {"label": "Published projects", "value": counts.get("projects", 0) + counts.get("case-studies", 0), "icon": "kanban"},
            {"label": "Published services", "value": counts.get("services", 0), "icon": "briefcase"},
            {"label": "Categories", "value": Category.objects.count(), "icon": "diagram-3"},
        ]
        if user.has_perm("core.manage_leads") or user.has_perm("core.manage_assigned_leads"):
            leads = visible_leads(user)
            by_status = dict(leads.values_list("status").annotate(n=Count("id")))
            total = sum(by_status.values())
            ctx["lead_stats"] = [
                {"label": "Total leads", "value": total, "icon": "people", "url": "?"},
                {"label": "New leads", "value": by_status.get("new", 0), "icon": "inbox", "url": "?status=new"},
                {"label": "Qualified leads", "value": by_status.get("qualified", 0), "icon": "patch-check", "url": "?status=qualified"},
                {"label": "Converted leads", "value": by_status.get("converted", 0), "icon": "trophy", "url": "?status=converted"},
            ]
            ctx["conversion_rate"] = round(by_status.get("converted", 0) / total * 100, 1) if total else 0
            ctx["recent_leads"] = leads.select_related("form", "assigned_to").order_by("-created_at")[:7]
            labels, series = day_series(leads, "created_at", 30)
            ctx["chart"] = {"labels": labels, "leads": series,
                            "status": [{"label": Lead.Status(k).label, "n": v} for k, v in sorted(by_status.items())]}
            ctx["status_badges"] = STATUS_BADGES
            ctx["due_followups"] = leads.filter(follow_up_at__lte=timezone.localdate()).exclude(status__in=["converted", "lost"]).count()
        if user.has_perm("cms.view_contentitem"):
            ctx["recent_content"] = ContentItem.objects.select_related("content_type", "updated_by").order_by("-updated_at")[:7]
        if user.has_perm("core.review_content"):
            ctx["pending_review"] = ContentItem.objects.filter(status=Status.PENDING).count()
        if user.has_perm("core.moderate_comments"):
            ctx["pending_comments"] = Comment.objects.filter(status=Comment.Status.PENDING).count()
        if user.has_perm("core.manage_users"):
            from apps.accounts.models import CustomUser

            since = timezone.now() - timedelta(days=30)
            ctx["recent_signins"] = CustomUser.objects.filter(last_login__gte=since).order_by("-last_login")[:5]
        ctx["types"] = ContentTypeDefinition.objects.filter(show_in_admin_nav=True)
        return ctx
