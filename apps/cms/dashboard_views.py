from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from apps.core.models import Status
from apps.dashboard.generic import Col, DashDeleteView, DashListView, audit
from apps.dashboard.mixins import DashboardPermissionMixin

from .forms import ContentItemForm, ContentTypeForm, FieldDefinitionFormSet, StaffReplyForm
from .models import Comment, ContentItem, ContentRevision, ContentTypeDefinition
from .permissions import allowed_statuses, can_delete_item, can_edit_item, can_publish, editable_items

STATUS_BADGES = {"draft": "secondary", "pending": "warning", "published": "success", "archived": "dark",
                 "approved": "success", "spam": "danger", "rejected": "dark"}


# ---------------------------------------------------------------- content types

class ContentTypeList(DashListView):
    model = ContentTypeDefinition
    required_permissions = ("core.manage_content_types",)
    title = "Content Types"
    subtitle = "Define what kinds of content the website holds. New types appear in the sidebar and on the website automatically."
    create_url_name = "cms:type_create"
    create_label = "New content type"
    edit_url_name = "cms:type_edit"
    search_fields = ("name", "slug")

    def base_queryset(self):
        return ContentTypeDefinition.objects.annotate(n=Count("items"), nf=Count("fields", distinct=True))

    columns = [
        Col("Name", "plural_name", link=True), Col("URL", lambda o: f"/{o.slug}/"), Col("Fields", "nf", css="text-center"),
        Col("Records", "n", css="text-center"),
        Col("Public", lambda o: "Yes" if o.is_public else "No"), Col("Type", lambda o: "System" if o.is_system else "Custom"),
    ]

    def can_delete(self, obj):
        return False


class ContentTypeEditor(DashboardPermissionMixin, View):
    required_permissions = ("core.manage_content_types",)
    template_name = "dashboard/cms/type_form.html"

    def get_object(self):
        return get_object_or_404(ContentTypeDefinition, pk=self.kwargs["pk"]) if "pk" in self.kwargs else ContentTypeDefinition()

    def render_page(self, request, obj, form, formset):
        crumbs = [("Dashboard", reverse("dashboard:home")), ("Content Types", reverse("cms:types")), (str(obj) if obj.pk else "New content type", None)]
        return render(request, self.template_name, {"object": obj, "form": form, "formset": formset, "breadcrumbs": crumbs,
                                                    "fieldsets": [(lbl, [form[n] for n in names if n in form.fields]) for lbl, names in form.FIELDSETS]})

    def get(self, request, pk=None):
        obj = self.get_object()
        return self.render_page(request, obj, ContentTypeForm(instance=obj), FieldDefinitionFormSet(instance=obj, prefix="fields"))

    @transaction.atomic
    def post(self, request, pk=None):
        obj = self.get_object()
        created = obj.pk is None
        form = ContentTypeForm(request.POST, instance=obj)
        formset = FieldDefinitionFormSet(request.POST, instance=obj, prefix="fields")
        if form.is_valid() and formset.is_valid():
            obj = form.save()
            formset.instance = obj
            formset.save()
            if created:
                from apps.templates_manager.services import create_templates_for_type

                create_templates_for_type(obj, request.user)
            audit.info("content type saved pk=%s by=%s", obj.pk, request.user.pk)
            messages.success(request, f"{obj.plural_name} saved." + (" Listing and detail templates were created; it is now in the sidebar." if created else ""))
            return redirect("cms:type_edit", pk=obj.pk)
        return self.render_page(request, obj, form, formset)


class ContentTypeDelete(DashDeleteView):
    model = ContentTypeDefinition
    required_permissions = ("core.manage_content_types",)
    list_url_name = "cms:types"

    def check_object(self, obj):
        if obj.is_system:
            return False
        if obj.items.exists():
            raise PermissionDenied("Delete or move this type's records first.")
        return True


# ---------------------------------------------------------------- content items

class TypeMixin:
    def dispatch(self, request, *args, **kwargs):
        self.ctype = get_object_or_404(ContentTypeDefinition, slug=kwargs["type_slug"])
        return super().dispatch(request, *args, **kwargs)


class ItemList(TypeMixin, DashListView):
    model = ContentItem
    required_permissions = ("cms.view_contentitem",)
    template_name = "dashboard/cms/item_list.html"
    search_fields = ("title", "summary", "slug")
    sorts = {"title": "title", "updated": "updated_at", "published": "published_at", "status": "status", "position": "position"}
    default_sort = "-updated"
    edit_url_name = "cms:item_edit"
    delete_url_name = "cms:item_delete"

    def get_filters(self):
        from apps.categories.models import Category

        f = [("status", "Status", Status.choices, "status")]
        cats = Category.objects.filter(content_type=self.ctype).order_by("path")
        if cats.exists():
            f.append(("category", "Category", [(str(c.pk), str(c)) for c in cats], "categories__pk"))
        f.append(("mine", "Owner", [("1", "Mine / assigned to me")], None))
        return f

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.GET.get("mine") == "1":
            u = self.request.user
            qs = qs.filter(Q(author=u) | Q(created_by=u) | Q(assigned_editor=u))
        return qs

    def base_queryset(self):
        return (ContentItem.objects.filter(content_type=self.ctype)
                .select_related("author", "assigned_editor", "featured_image").prefetch_related("categories"))

    def url_kwargs(self, obj):
        return {"type_slug": self.ctype.slug, "pk": obj.pk}

    def list_kwargs(self):
        return {"type_slug": self.ctype.slug}

    def edit_url(self, obj):
        return reverse("cms:item_edit", kwargs=self.url_kwargs(obj))

    def can_create(self):
        return self.request.user.has_perm("cms.add_contentitem")

    def can_delete(self, obj):
        return can_delete_item(self.request.user, obj)

    def get_context_data(self, **kwargs):
        self.create_url_name = "cms:item_create"
        self.title = self.ctype.plural_name
        self.create_label = f"New {self.ctype.singular_name.lower()}"
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        for row in ctx["rows"]:
            row["can_edit"] = can_edit_item(user, row["obj"])
        ctx.update(ctype=self.ctype, status_badges=STATUS_BADGES, now=timezone.now(),
                   counts=dict(ContentItem.objects.filter(content_type=self.ctype).values_list("status").annotate(n=Count("id"))))
        return ctx


class ItemEditor(TypeMixin, DashboardPermissionMixin, View):
    template_name = "dashboard/cms/item_form.html"

    def get_object(self):
        if "pk" in self.kwargs:
            item = get_object_or_404(ContentItem.objects.select_related("content_type"), pk=self.kwargs["pk"], content_type=self.ctype)
            if not editable_items(self.request.user, ContentItem.objects.filter(pk=item.pk)).exists():
                raise PermissionDenied("You can only open content you created or that is assigned to you.")
            return item
        if not self.request.user.has_perm("cms.add_contentitem"):
            raise PermissionDenied
        return ContentItem(content_type=self.ctype, author=self.request.user)

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.has_perm("cms.view_contentitem"):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def render_page(self, request, item, form, read_only=False):
        crumbs = [("Dashboard", reverse("dashboard:home")), (self.ctype.plural_name, reverse("cms:items", args=[self.ctype.slug])),
                  (item.title if item.pk else f"New {self.ctype.singular_name.lower()}", None)]
        sets = form.fieldsets
        return render(request, self.template_name, {
            "item": item, "form": form, "ctype": self.ctype, "breadcrumbs": crumbs, "read_only": read_only,
            "main_sets": [(lbl, [form[n] for n in names]) for lbl, names in sets["main"] if names],
            "side_sets": [(lbl, [form[n] for n in names]) for lbl, names in sets["side"] if names],
            "can_publish": can_publish(request.user), "status_badges": STATUS_BADGES,
            "revisions": item.revisions.select_related("created_by")[:10] if item.pk else [],
            "comment_count": item.comments.count() if item.pk else 0,
        })

    def get(self, request, type_slug, pk=None):
        item = self.get_object()
        read_only = bool(item.pk) and not can_edit_item(request.user, item)
        form = ContentItemForm(instance=item, content_type=self.ctype, user=request.user)
        if read_only:
            for f in form.fields.values():
                f.disabled = True
        return self.render_page(request, item, form, read_only)

    @transaction.atomic
    def post(self, request, type_slug, pk=None):
        item = self.get_object()
        if item.pk and not can_edit_item(request.user, item):
            raise PermissionDenied("This record is read-only for your role.")
        if not item.pk and not request.user.has_perm("cms.add_contentitem"):
            raise PermissionDenied
        form = ContentItemForm(request.POST, instance=item, content_type=self.ctype, user=request.user)
        if not form.is_valid():
            messages.error(request, "Please correct the highlighted fields.")
            return self.render_page(request, item, form)
        item = form.save(commit=False)
        action = request.POST.get("action", "save")
        allowed = allowed_statuses(request.user, item)
        if action == "submit":
            item.status = Status.PENDING
        elif action == "publish" and Status.PUBLISHED in allowed:
            item.mark_published(request.user)
        elif action == "draft":
            item.status = Status.DRAFT
        if item.status not in allowed:
            raise PermissionDenied("Your role cannot set this status.")
        if item.status == Status.PUBLISHED:
            if not item.published_at:
                item.published_at = timezone.now()
            if not item.approved_by_id:
                item.approved_by, item.approved_at = request.user, timezone.now()
        if not item.pk:
            item.created_by = request.user
            if not item.author_id and self.ctype.supports_author:
                item.author = request.user
        item.updated_by = request.user
        item.save()
        form.save_m2m()
        form.save_tags(item)
        ContentRevision.objects.create(item=item, snapshot=item.snapshot(), created_by=request.user, note=f"{action}: {item.get_status_display()}")
        audit.info("content saved pk=%s status=%s by=%s", item.pk, item.status, request.user.pk)
        msg = {"submit": "submitted for review", "publish": "published", "draft": "saved as draft"}.get(action, "saved")
        messages.success(request, f"'{item.title}' {msg}.")
        if action == "preview":
            return redirect(reverse("cms:item_edit", args=[self.ctype.slug, item.pk]) + "?preview=1")
        return redirect("cms:item_edit", type_slug=self.ctype.slug, pk=item.pk)


class ItemDelete(DashDeleteView):
    model = ContentItem
    required_permissions = ("cms.delete_contentitem",)
    list_url_name = "cms:items"

    def check_object(self, obj):
        return can_delete_item(self.request.user, obj)

    def list_kwargs(self, obj):
        return {"type_slug": obj.content_type.slug}


class ItemPreview(DashboardPermissionMixin, View):
    """Renders any record (any status) through its detail template, for signed-in staff only."""

    required_permissions = ("cms.view_contentitem",)

    def get(self, request, type_slug, pk):
        from apps.content.views import render_item

        item = get_object_or_404(ContentItem.objects.select_related("content_type", "author"), pk=pk, content_type__slug=type_slug)
        if not editable_items(request.user, ContentItem.objects.filter(pk=pk)).exists() and not request.user.has_perm("core.review_content"):
            raise PermissionDenied
        return render_item(request, item, preview=True)


class ItemRevisions(DashboardPermissionMixin, TemplateView):
    template_name = "dashboard/cms/revisions.html"
    required_permissions = ("cms.change_contentitem",)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        item = get_object_or_404(ContentItem, pk=self.kwargs["pk"], content_type__slug=self.kwargs["type_slug"])
        if not can_edit_item(self.request.user, item):
            raise PermissionDenied
        ctx.update(item=item, revisions=item.revisions.select_related("created_by")[:50],
                   breadcrumbs=[("Dashboard", reverse("dashboard:home")), (item.content_type.plural_name, reverse("cms:items", args=[item.content_type.slug])),
                                (item.title, reverse("cms:item_edit", args=[item.content_type.slug, item.pk])), ("Revisions", None)])
        return ctx


class ItemRestore(DashboardPermissionMixin, View):
    http_method_names = ["post"]
    required_permissions = ("cms.change_contentitem",)

    def post(self, request, type_slug, pk, rid):
        item = get_object_or_404(ContentItem, pk=pk, content_type__slug=type_slug)
        if not can_edit_item(request.user, item):
            raise PermissionDenied
        rev = get_object_or_404(ContentRevision, pk=rid, item=item)
        item.restore(rev.snapshot)
        if ContentItem.objects.filter(content_type=item.content_type, slug=item.slug).exclude(pk=item.pk).exists():
            messages.error(request, "Cannot restore: another record now uses that slug.")
            return redirect("cms:item_revisions", type_slug=type_slug, pk=pk)
        item.updated_by = request.user
        item.save()
        if "categories" in rev.snapshot:
            item.categories.set(rev.snapshot["categories"])
        if "tags" in rev.snapshot:
            item.tags.set(rev.snapshot["tags"])
        ContentRevision.objects.create(item=item, snapshot=item.snapshot(), created_by=request.user, note=f"Restored revision from {rev.created_at:%Y-%m-%d %H:%M}")
        messages.success(request, "Revision restored. The status was not changed.")
        return redirect("cms:item_edit", type_slug=type_slug, pk=pk)


class ReviewQueue(DashListView):
    model = ContentItem
    required_permissions = ("core.review_content",)
    title = "Review queue"
    subtitle = "Content submitted for review."
    template_name = "dashboard/generic/list.html"
    columns = [Col("Title", "title", link=True), Col("Type", "content_type.singular_name"), Col("Author", "author"),
               Col("Submitted", lambda o: o.updated_at.strftime("%b %d, %Y %H:%M"))]

    def base_queryset(self):
        return ContentItem.objects.filter(status=Status.PENDING).select_related("content_type", "author").order_by("updated_at")

    def edit_url(self, obj):
        return reverse("cms:item_edit", args=[obj.content_type.slug, obj.pk])


# ---------------------------------------------------------------- comments

class CommentList(DashListView):
    model = Comment
    required_permissions = ("core.moderate_comments",)
    template_name = "dashboard/cms/comment_list.html"
    title = "Comments"
    search_fields = ("name", "email", "body", "item__title")
    filters = [("status", "Status", Comment.Status.choices, "status")]
    paginate_by = 30

    def base_queryset(self):
        return Comment.objects.select_related("item", "item__content_type", "parent").order_by("-created_at")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["counts"] = dict(Comment.objects.values_list("status").annotate(n=Count("id")))
        ctx["status_badges"] = STATUS_BADGES
        ctx["reply_form"] = StaffReplyForm()
        return ctx


class CommentAction(DashboardPermissionMixin, View):
    http_method_names = ["post"]
    required_permissions = ("core.moderate_comments",)

    def post(self, request, pk):
        comment = get_object_or_404(Comment, pk=pk)
        action = request.POST.get("action")
        if action == "delete":
            comment.delete()
            messages.success(request, "Comment deleted.")
        elif action in ("approved", "rejected", "spam", "pending"):
            comment.status = action
            comment.moderated_by, comment.moderated_at = request.user, timezone.now()
            comment.save(update_fields=["status", "moderated_by", "moderated_at"])
            messages.success(request, f"Comment marked {comment.get_status_display().lower()}.")
        elif action == "reply":
            form = StaffReplyForm(request.POST)
            if form.is_valid():
                root = comment.parent or comment
                Comment.objects.create(item=comment.item, parent=root, name=request.user.get_full_name() or request.user.get_short_name(),
                                       email=request.user.email, body=form.cleaned_data["body"], status=Comment.Status.APPROVED,
                                       is_staff_reply=True, moderated_by=request.user, moderated_at=timezone.now())
                if comment.status == Comment.Status.PENDING:
                    comment.status = Comment.Status.APPROVED
                    comment.save(update_fields=["status"])
                messages.success(request, "Reply published.")
        return redirect(request.POST.get("next") or reverse("cms:comments"))
