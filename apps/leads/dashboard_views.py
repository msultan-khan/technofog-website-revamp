import csv
from datetime import datetime, time, timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from apps.dashboard.generic import Col, DashDeleteView, DashListView, audit
from apps.dashboard.mixins import DashboardAccessMixin, DashboardPermissionMixin

from .forms import LeadFormFieldFormSet, LeadFormForm, LeadNoteForm, LeadUpdateForm
from .models import Lead, LeadForm, LeadNote
from .services import assign_lead

STATUS_BADGES = {"new": "primary", "contacted": "info", "qualified": "warning", "proposal_sent": "secondary", "converted": "success", "lost": "dark"}


def can_manage_all(user):
    return user.has_perm("core.manage_leads")


def visible_leads(user):
    qs = Lead.objects.all()
    if can_manage_all(user):
        return qs
    if user.has_perm("core.manage_assigned_leads"):
        return qs.filter(assigned_to=user)
    return qs.none()


class LeadAccessMixin(DashboardAccessMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not (can_manage_all(request.user) or request.user.has_perm("core.manage_assigned_leads")):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


def filtered_leads(request):
    qs = visible_leads(request.user).select_related("form", "assigned_to")
    g = request.GET
    q = g.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(email__icontains=q) | Q(company__icontains=q) | Q(message__icontains=q) | Q(phone__icontains=q))
    if g.get("status") in Lead.Status.values:
        qs = qs.filter(status=g["status"])
    if g.get("inquiry") in LeadForm.Purpose.values:
        qs = qs.filter(inquiry_type=g["inquiry"])
    owner = g.get("owner", "")
    if owner == "me":
        qs = qs.filter(assigned_to=request.user)
    elif owner == "none":
        qs = qs.filter(assigned_to__isnull=True)
    elif owner.isdigit() and can_manage_all(request.user):
        qs = qs.filter(assigned_to_id=int(owner))
    for key, op in (("from", "gte"), ("to", "lte")):
        val = g.get(key, "")
        try:
            d = datetime.strptime(val, "%Y-%m-%d").date()
        except ValueError:
            continue
        bound = timezone.make_aware(datetime.combine(d, time.min if op == "gte" else time.max))
        qs = qs.filter(**{f"created_at__{op}": bound})
    if g.get("follow_up") == "due":
        qs = qs.filter(follow_up_at__lte=timezone.localdate()).exclude(status__in=["converted", "lost"])
    sort = g.get("sort", "-created")
    sorts = {"created": "created_at", "name": "name", "status": "status", "company": "company", "follow_up": "follow_up_at"}
    if sort.lstrip("-") in sorts:
        qs = qs.order_by(("-" if sort.startswith("-") else "") + sorts[sort.lstrip("-")])
    return qs


class LeadList(LeadAccessMixin, DashListView):
    model = Lead
    template_name = "dashboard/leads/list.html"
    title = "Leads"
    paginate_by = 30

    def get_queryset(self):
        return filtered_leads(self.request)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        base = visible_leads(self.request.user)
        User = get_user_model()
        ctx.update(
            status_choices=Lead.Status.choices, inquiry_choices=LeadForm.Purpose.choices, status_badges=STATUS_BADGES,
            counts=dict(base.values_list("status").annotate(n=Count("id"))), total_visible=base.count(),
            owners=User.objects.filter(assigned_leads__isnull=False).distinct() if can_manage_all(self.request.user) else [],
            g=self.request.GET, can_export=can_manage_all(self.request.user), today=timezone.localdate(),
            due=base.filter(follow_up_at__lte=timezone.localdate()).exclude(status__in=["converted", "lost"]).count(),
        )
        return ctx


class LeadExport(DashboardPermissionMixin, View):
    required_permissions = ("core.manage_leads",)

    def get(self, request):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="leads-{timezone.localdate():%Y%m%d}.csv"'
        response.write("﻿")
        w = csv.writer(response)
        w.writerow(["Created", "Name", "Email", "Phone", "Company", "Job title", "Inquiry", "Form", "Service", "Status", "Assigned to",
                    "Follow-up", "Source page", "UTM source", "UTM medium", "UTM campaign", "Message", "Extra"])

        def safe(v):
            v = "" if v is None else str(v)
            return "'" + v if v[:1] in ("=", "+", "-", "@") else v  # spreadsheet formula injection guard

        for lead in filtered_leads(request).iterator():
            w.writerow([safe(x) for x in (
                timezone.localtime(lead.created_at).strftime("%Y-%m-%d %H:%M"), lead.name, lead.email, lead.phone, lead.company, lead.designation,
                lead.get_inquiry_type_display(), lead.form.name if lead.form else "", lead.interested_service, lead.get_status_display(),
                lead.assigned_to or "", lead.follow_up_at or "", lead.source_path, lead.utm_source, lead.utm_medium, lead.utm_campaign,
                lead.message, "; ".join(f"{k}: {v}" for k, v in (lead.extra or {}).items()))])
        audit.info("leads exported by=%s", request.user.pk)
        return response


class LeadDetail(LeadAccessMixin, View):
    template_name = "dashboard/leads/detail.html"

    def get_lead(self, pk):
        return get_object_or_404(visible_leads(self.request.user).select_related("form", "assigned_to", "source_item", "source_item__content_type"), pk=pk)

    def render_page(self, request, lead, update_form=None, note_form=None):
        crumbs = [("Dashboard", reverse("dashboard:home")), ("Leads", reverse("leads:list")), (str(lead.name or lead.email), None)]
        return render(request, self.template_name, {
            "lead": lead, "breadcrumbs": crumbs, "status_badges": STATUS_BADGES,
            "update_form": update_form or LeadUpdateForm(instance=lead, can_assign=can_manage_all(request.user)),
            "note_form": note_form or LeadNoteForm(), "notes": lead.notes.select_related("author"),
            "assignments": lead.assignments.select_related("assigned_to", "assigned_by")[:20],
            "magnets": lead.magnet_submissions.select_related("magnet"),
            "other_leads": visible_leads(request.user).filter(email__iexact=lead.email).exclude(pk=lead.pk)[:10],
        })

    def get(self, request, pk):
        return self.render_page(request, self.get_lead(pk))

    @transaction.atomic
    def post(self, request, pk):
        lead = self.get_lead(pk)
        if not request.user.has_perm("leads.change_lead") and not can_manage_all(request.user):
            raise PermissionDenied
        if "body" in request.POST:
            form = LeadNoteForm(request.POST)
            if form.is_valid():
                LeadNote.objects.create(lead=lead, author=request.user, body=form.cleaned_data["body"])
                messages.success(request, "Note added.")
                return redirect("leads:detail", pk=pk)
            return self.render_page(request, lead, note_form=form)
        old_status, old_owner = lead.status, lead.assigned_to
        form = LeadUpdateForm(request.POST, instance=lead, can_assign=can_manage_all(request.user))
        if not form.is_valid():
            return self.render_page(request, lead, update_form=form)
        new_owner = form.cleaned_data.get("assigned_to") if can_manage_all(request.user) else old_owner
        lead = form.save(commit=False)
        lead.assigned_to = old_owner
        lead.save()
        if new_owner != old_owner:
            assign_lead(lead, new_owner, request.user)
        if lead.status != old_status:
            LeadNote.objects.create(lead=lead, author=request.user, is_system=True,
                                    body=f"Status changed from {Lead.Status(old_status).label} to {lead.get_status_display()}.")
        audit.info("lead updated pk=%s by=%s", lead.pk, request.user.pk)
        messages.success(request, "Lead updated.")
        if not visible_leads(request.user).filter(pk=lead.pk).exists():
            return redirect("leads:list")
        return redirect("leads:detail", pk=pk)


class LeadDelete(DashDeleteView):
    model = Lead
    required_permissions = ("core.manage_leads", "leads.delete_lead")
    list_url_name = "leads:list"


# ---------------------------------------------------------------- lead forms

class LeadFormList(DashListView):
    model = LeadForm
    required_permissions = ("core.manage_lead_forms",)
    title = "Lead forms"
    subtitle = "Forms used in Contact form sections, the consultation page and lead magnets."
    create_url_name = "leads:form_create"
    create_label = "New form"
    edit_url_name = "leads:form_edit"
    delete_url_name = "leads:form_delete"
    search_fields = ("name", "slug")
    columns = [Col("Form", "name", link=True), Col("Purpose", "get_purpose_display"), Col("Slug", "slug"), Col("Fields", "nf", css="text-center"),
               Col("Submissions", "nl", css="text-center"), Col("Active", lambda o: "Yes" if o.is_active else "No")]

    def base_queryset(self):
        return LeadForm.objects.annotate(nf=Count("fields", distinct=True), nl=Count("leads", distinct=True))


class LeadFormEditor(DashboardPermissionMixin, View):
    required_permissions = ("core.manage_lead_forms",)
    template_name = "dashboard/leads/form_editor.html"

    def get_object(self):
        return get_object_or_404(LeadForm, pk=self.kwargs["pk"]) if "pk" in self.kwargs else LeadForm()

    def render_page(self, request, obj, form, formset):
        crumbs = [("Dashboard", reverse("dashboard:home")), ("Lead forms", reverse("leads:forms")), (obj.name if obj.pk else "New form", None)]
        return render(request, self.template_name, {"object": obj, "form": form, "formset": formset, "breadcrumbs": crumbs})

    def get(self, request, pk=None):
        obj = self.get_object()
        return self.render_page(request, obj, LeadFormForm(instance=obj), LeadFormFieldFormSet(instance=obj, prefix="fields"))

    @transaction.atomic
    def post(self, request, pk=None):
        obj = self.get_object()
        form = LeadFormForm(request.POST, instance=obj)
        formset = LeadFormFieldFormSet(request.POST, instance=obj, prefix="fields")
        if form.is_valid() and formset.is_valid():
            obj = form.save()
            formset.instance = obj
            formset.save()
            if not obj.fields.filter(Q(field_type="email") | Q(maps_to="email")).exists():
                messages.warning(request, "This form has no email field. Visitors cannot submit it until you add one.")
            else:
                messages.success(request, "Form saved.")
            return redirect("leads:form_edit", pk=obj.pk)
        return self.render_page(request, obj, form, formset)


class LeadFormDelete(DashDeleteView):
    model = LeadForm
    required_permissions = ("core.manage_lead_forms",)
    list_url_name = "leads:forms"
