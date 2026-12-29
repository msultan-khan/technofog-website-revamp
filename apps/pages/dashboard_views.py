from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from apps.cms.permissions import can_publish
from apps.core.models import Status
from apps.dashboard.generic import DashDeleteView, DashListView, audit
from apps.dashboard.mixins import DashboardPermissionMixin
from apps.templates_manager.dashboard_views import page_target, preview_from_request, render_builder, save_from_request

from .forms import DynamicPageForm
from .listing_pages import ensure_services_listing_page, listing_content_type
from .models import DynamicPage, PageRevision


class PageList(DashListView):
    model = DynamicPage
    required_permissions = ("pages.view_dynamicpage",)
    template_name = "dashboard/pages/list.html"
    title = "Pages"
    search_fields = ("title", "full_path")
    filters = [("status", "Status", Status.choices, "status")]
    paginate_by = 100

    def base_queryset(self):
        return DynamicPage.objects.select_related("template", "parent").order_by("-is_homepage", "full_path")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["create_url"] = reverse("pages:create") if self.request.user.has_perm("pages.add_dynamicpage") else ""
        return ctx


class PageEditor(DashboardPermissionMixin, View):
    template_name = "dashboard/pages/form.html"

    def get_object(self):
        if "pk" in self.kwargs:
            return get_object_or_404(DynamicPage, pk=self.kwargs["pk"])
        return DynamicPage()

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            needed = "pages.change_dynamicpage" if "pk" in kwargs else "pages.add_dynamicpage"
            if not request.user.has_perm(needed):
                raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def render_page(self, request, page, form):
        sets = form.fieldsets
        crumbs = [("Dashboard", reverse("dashboard:home")), ("Pages", reverse("pages:list")), (page.title if page.pk else "New page", None)]
        read_only = bool(page.pk) and not can_publish(request.user) and page.status in (Status.PUBLISHED, Status.ARCHIVED)
        return render(request, self.template_name, {
            "page": page, "form": form, "breadcrumbs": crumbs, "can_publish": can_publish(request.user), "read_only": read_only,
            "main_sets": [(lbl, [form[n] for n in names if n in form.fields]) for lbl, names in sets["main"]],
            "side_sets": [(lbl, [form[n] for n in names if n in form.fields]) for lbl, names in sets["side"]],
            "revisions": page.revisions.select_related("created_by")[:8] if page.pk else [],
        })

    def get(self, request, pk=None):
        page = self.get_object()
        return self.render_page(request, page, DynamicPageForm(instance=page, user=request.user))

    @transaction.atomic
    def post(self, request, pk=None):
        page = self.get_object()
        if page.pk and not can_publish(request.user) and page.status in (Status.PUBLISHED, Status.ARCHIVED):
            raise PermissionDenied("Published pages can only be changed by a publisher.")
        form = DynamicPageForm(request.POST, instance=page, user=request.user)
        if not form.is_valid():
            messages.error(request, "Please correct the highlighted fields.")
            return self.render_page(request, page, form)
        page = form.save(commit=False)
        action = request.POST.get("action", "save")
        if action == "submit":
            page.status = Status.PENDING
        elif action == "publish" and can_publish(request.user):
            page.mark_published(request.user)
        if page.status == Status.PUBLISHED and not can_publish(request.user):
            raise PermissionDenied
        if page.status == Status.PUBLISHED and not page.published_at:
            page.published_at = timezone.now()
        if not page.pk:
            page.created_by = request.user
        page.updated_by = request.user
        first_custom = page.use_custom_sections and not (page.draft_config or {}).get("sections")
        page.save()
        PageRevision.objects.create(page=page, snapshot=page.snapshot(), created_by=request.user, note=f"{action}: {page.get_status_display()}")
        audit.info("page saved pk=%s by=%s", page.pk, request.user.pk)
        messages.success(request, f"Page '{page.title}' saved.")
        if first_custom:
            if page.template and (page.template.published_config or {}).get("sections"):
                page.save_draft(page.template.published_config)
            return redirect("pages:builder", pk=page.pk)
        return redirect("pages:edit", pk=page.pk)


class PageDelete(DashDeleteView):
    model = DynamicPage
    required_permissions = ("pages.delete_dynamicpage",)
    list_url_name = "pages:list"

    def check_object(self, obj):
        if obj.is_homepage:
            messages.error(self.request, "The homepage cannot be deleted.")
            return False
        if listing_content_type(obj):
            messages.error(self.request, "The services page cannot be deleted.")
            return False
        return True


class BuilderPerm(DashboardPermissionMixin):
    required_permissions = ("pages.change_dynamicpage",)

    def get_page(self, pk):
        return get_object_or_404(DynamicPage, pk=pk)


class PageBuilder(BuilderPerm, View):
    def get(self, request, pk):
        return render_builder(request, page_target(self.get_page(pk)))


class PageBuilderSave(BuilderPerm, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        page = get_object_or_404(DynamicPage, pk=pk)
        return save_from_request(request, page_target(page), allow_publish=can_publish(request.user))


class PageBuilderPreview(BuilderPerm, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        return preview_from_request(request, page_target(get_object_or_404(DynamicPage, pk=pk)))


class PagePreview(DashboardPermissionMixin, View):
    required_permissions = ("pages.view_dynamicpage",)

    def get(self, request, pk):
        from apps.content.views import render_page

        return render_page(request, get_object_or_404(DynamicPage, pk=pk), preview=True)


class HomepageBuilder(DashboardPermissionMixin, View):
    required_permissions = ("pages.change_dynamicpage",)

    def get(self, request):
        page = DynamicPage.objects.filter(is_homepage=True).first()
        if not page:
            page = DynamicPage.objects.create(title="Home", is_homepage=True, use_custom_sections=True, status=Status.DRAFT, created_by=request.user)
        return redirect("pages:builder", pk=page.pk)


class ServicesPageBuilder(DashboardPermissionMixin, View):
    required_permissions = ("pages.change_dynamicpage",)

    def get(self, request):
        page = ensure_services_listing_page(request.user)
        if page is None:
            messages.error(request, "The Services content type is missing, so the services page cannot be opened.")
            return redirect("pages:list")
        return redirect("pages:builder", pk=page.pk)


class PageRevisions(DashboardPermissionMixin, View):
    required_permissions = ("pages.change_dynamicpage",)

    def get(self, request, pk):
        page = get_object_or_404(DynamicPage, pk=pk)
        crumbs = [("Dashboard", reverse("dashboard:home")), ("Pages", reverse("pages:list")), (page.title, reverse("pages:edit", args=[pk])), ("Revisions", None)]
        return render(request, "dashboard/pages/revisions.html", {"page": page, "revisions": page.revisions.select_related("created_by")[:50], "breadcrumbs": crumbs})

    def post(self, request, pk):
        page = get_object_or_404(DynamicPage, pk=pk)
        if page.status == Status.PUBLISHED and not can_publish(request.user):
            raise PermissionDenied
        rev = get_object_or_404(PageRevision, pk=request.POST.get("revision"), page=page)
        page.restore(rev.snapshot)
        page.updated_by = request.user
        try:
            page.full_clean(exclude=["full_path"])
        except Exception as exc:  # noqa: BLE001
            messages.error(request, f"Cannot restore this revision: {exc}")
            return redirect("pages:revisions", pk=pk)
        page.save()
        PageRevision.objects.create(page=page, snapshot=page.snapshot(), created_by=request.user, note=f"Restored revision from {rev.created_at:%Y-%m-%d %H:%M}")
        messages.success(request, "Revision restored. Section changes are in the draft; publish them from the builder.")
        return redirect("pages:edit", pk=pk)
