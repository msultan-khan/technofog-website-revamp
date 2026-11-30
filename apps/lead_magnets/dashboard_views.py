from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.dashboard.generic import Col, DashCreateView, DashDeleteView, DashListView, DashUpdateView

from .forms import LeadMagnetForm
from .models import LeadMagnet, LeadMagnetSubmission


class Perm:
    required_permissions = ("core.manage_lead_forms",)


class MagnetList(Perm, DashListView):
    model = LeadMagnet
    title = "Lead Magnets"
    subtitle = "Gated guides, checklists, audits and assessments. Visitors complete a form before access."
    create_url_name = "lead_magnets:create"
    create_label = "New lead magnet"
    edit_url_name = "lead_magnets:edit"
    delete_url_name = "lead_magnets:delete"
    row_actions = [("Submissions", "lead_magnets:submissions", "people")]
    search_fields = ("title", "slug")
    columns = [Col("Lead magnet", "title", link=True), Col("Status", "get_status_display"), Col("Landing page", lambda o: o.get_absolute_url()),
               Col("File", lambda o: "Yes" if o.file else "No"), Col("Sign-ups", "n", css="text-center"),
               Col("Downloads", lambda o: sum(s.download_count for s in o.submissions.all()), css="text-center")]

    def base_queryset(self):
        return LeadMagnet.objects.annotate(n=Count("submissions")).prefetch_related("submissions")


class MagnetCreate(Perm, DashCreateView):
    model = LeadMagnet
    form_class = LeadMagnetForm
    title = "New lead magnet"
    list_url_name = "lead_magnets:list"
    list_label = "Lead Magnets"
    template_name = "dashboard/generic/form.html"

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class MagnetUpdate(Perm, DashUpdateView):
    model = LeadMagnet
    form_class = LeadMagnetForm
    list_url_name = "lead_magnets:list"
    list_label = "Lead Magnets"

    def form_valid(self, form):
        form.instance.updated_by = self.request.user
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["view_url"] = self.object.get_absolute_url()
        return ctx


class MagnetDelete(Perm, DashDeleteView):
    model = LeadMagnet
    list_url_name = "lead_magnets:list"


class SubmissionList(Perm, DashListView):
    model = LeadMagnetSubmission
    columns = [Col("Name", "lead.name"), Col("Email", "lead.email"), Col("Company", "lead.company"),
               Col("Submitted", lambda o: o.created_at.strftime("%b %d, %Y %H:%M")), Col("Downloads", "download_count", css="text-center"),
               Col("Link valid", lambda o: "Yes" if o.is_valid else "Expired")]

    def dispatch(self, request, *args, **kwargs):
        self.magnet = get_object_or_404(LeadMagnet, pk=kwargs["pk"])
        return super().dispatch(request, *args, **kwargs)

    def base_queryset(self):
        return self.magnet.submissions.select_related("lead", "magnet")

    def edit_url(self, obj):
        return reverse("leads:detail", args=[obj.lead_id])

    def get_context_data(self, **kwargs):
        self.title = f"Submissions: {self.magnet.title}"
        ctx = super().get_context_data(**kwargs)
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("Lead Magnets", reverse("lead_magnets:list")), (self.magnet.title, None)]
        return ctx
