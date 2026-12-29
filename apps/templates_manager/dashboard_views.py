"""Template builder (also used for page-specific sections and the homepage builder)."""
import json

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views import View

from apps.categories.models import Category
from apps.cms.models import ContentItem, ContentTypeDefinition
from apps.dashboard.generic import Col, DashCreateView, DashDeleteView, DashListView, DashUpdateView, audit
from apps.dashboard.mixins import DashboardPermissionMixin
from apps.lead_magnets.models import LeadMagnet
from apps.leads.models import LeadForm
from apps.pages.models import DynamicPage, PageRevision

from .forms import PageTemplateForm
from .models import PageTemplate, TemplateRevision
from .sections import ConfigError, registry_for_builder, seo_warnings, validate_config
from .services import binding_sources

MAX_BODY = 2 * 1024 * 1024


# ---------------------------------------------------------------- target abstraction

class Target:
    def __init__(self, obj, kind, content_type, label, urls, is_page=False):
        self.obj, self.kind, self.content_type, self.label, self.urls, self.is_page = obj, kind, content_type, label, urls, is_page

    @property
    def sources(self):
        return binding_sources(self.content_type if self.kind == "detail" else None)

    def validate(self, config):
        return validate_config(config, self.kind, [k for k, _ in self.sources])

    @property
    def inherits_template(self):
        return self.is_page and not (self.obj.use_custom_sections or self.obj.is_homepage)

    def publish(self, user, config):
        if self.is_page:
            if self.inherits_template:
                self.obj.use_custom_sections = True
                self.obj.save(update_fields=["use_custom_sections"])
            self.obj.publish_config(user, config)
            PageRevision.objects.create(page=self.obj, snapshot=self.obj.snapshot(), created_by=user, note=f"Sections published (v{self.obj.config_version})")
        else:
            self.obj.draft_config = config
            self.obj.publish(user)

    def samples(self):
        if self.kind == "detail":
            qs = ContentItem.objects.select_related("content_type").order_by("-status", "-updated_at")
            if self.content_type:
                qs = qs.filter(content_type=self.content_type)
            return [(str(i.pk), f"{i.title} ({i.get_status_display()})") for i in qs[:40]]
        if self.kind in ("listing", "category_landing"):
            out = []
            types = [self.content_type] if self.content_type else list(ContentTypeDefinition.objects.filter(is_public=True))
            for ct in types:
                out.append((f"type:{ct.pk}", f"{ct.plural_name} (all)"))
                for c in Category.objects.filter(content_type=ct).order_by("path")[:60]:
                    out.append((f"cat:{c.pk}", f"{ct.plural_name}: {c}"))
            return out
        if self.is_page:
            return [(str(self.obj.pk), self.obj.title)]
        pages = DynamicPage.objects.filter(Q(template=self.obj) | Q(is_homepage=True) if self.kind == "homepage" else Q(template=self.obj))[:30]
        return [(str(p.pk), p.title) for p in pages] or [("", "Sample page")]


def template_target(tpl):
    urls = {"save": reverse("templates_manager:save", args=[tpl.pk]), "preview": reverse("templates_manager:preview", args=[tpl.pk]),
            "back": reverse("templates_manager:list"), "settings": reverse("templates_manager:settings", args=[tpl.pk]),
            "revisions": reverse("templates_manager:revisions", args=[tpl.pk])}
    return Target(tpl, tpl.kind, tpl.content_type, tpl.name, urls)


def page_target(page):
    from apps.pages.listing_pages import listing_content_type

    kind = "homepage" if page.is_homepage else "page"
    listing_type = listing_content_type(page)
    urls = {"save": reverse("pages:builder_save", args=[page.pk]), "preview": reverse("pages:builder_preview", args=[page.pk]),
            "back": reverse("pages:services_page") if listing_type else reverse("pages:list"),
            "settings": reverse("pages:edit", args=[page.pk]), "revisions": reverse("pages:revisions", args=[page.pk])}
    label = f"{page.title} (services page)" if listing_type else f"{page.title} (page sections)"
    return Target(page, kind, listing_type, label, urls, is_page=True)


def builder_lookups(target):
    ct = target.content_type
    return {
        "content_types": [[c.slug, c.plural_name] for c in ContentTypeDefinition.objects.all()],
        "lead_forms": [[f.slug, f.name] for f in LeadForm.objects.filter(is_active=True)],
        "lead_magnets": [[str(m.pk), m.title] for m in LeadMagnet.objects.all()],
        "categories": [[str(c.pk), f"{c.content_type.plural_name}: {c}"] for c in Category.objects.select_related("content_type", "parent").order_by("content_type__position", "path")],
        "fields": [[f.key, f.label] for f in ct.active_fields()] if ct else [],
        "sources": [list(s) for s in target.sources],
    }


def _editable_service_groups(config, target, lookups):
    """Open automatic service groups as editable content that belongs to this page."""
    from copy import deepcopy

    from .engine import service_groups_snapshot

    config = deepcopy(config)
    lookups["service_groups"] = service_groups_snapshot({"content_type": "services", "sort": "position", "limit": 12}, target.content_type)
    for section in config.get("sections", []):
        if section.get("type") != "service_groups":
            continue
        settings = section.setdefault("settings", {})
        if settings.get("groups_source") != "manual":
            settings["groups"] = service_groups_snapshot(settings, target.content_type)
            settings["groups_source"] = "manual"
    return config


def render_builder(request, target):
    obj = target.obj
    config = obj.draft_config if (obj.draft_config or {}).get("sections") else obj.published_config
    if target.inherits_template and not ((obj.draft_config or {}).get("sections") and obj.has_unpublished_changes):
        from apps.content.rendering import config_for

        config = config_for(obj.template, target.kind)
    if not (config or {}).get("sections"):
        from .defaults import fallback_config

        config = fallback_config(target.kind, target.content_type.slug if target.content_type else "")
    lookups = builder_lookups(target)
    config = _editable_service_groups(config, target, lookups)
    data = {
        "config": config, "registry": registry_for_builder(target.kind), "lookups": lookups, "urls": target.urls,
        "samples": target.samples(), "kind": target.kind, "warnings": seo_warnings(config),
        "unpublished": obj.has_unpublished_changes, "version": obj.config_version,
    }
    crumbs = [("Dashboard", reverse("dashboard:home")), ("Pages" if target.is_page else "Template Builder", target.urls["back"]), (target.label, None)]
    return render(request, "dashboard/templates_manager/builder.html", {"target": target, "builder_data": data, "breadcrumbs": crumbs, "obj": obj})


def _parse_config(request):
    if len(request.body) > MAX_BODY:
        raise ConfigError("Configuration is too large.")
    try:
        payload = json.loads(request.body.decode("utf-8")) if request.content_type == "application/json" else json.loads(request.POST.get("config", "{}"))
    except (ValueError, UnicodeDecodeError):
        raise ConfigError("Invalid configuration data.")
    return payload


def save_from_request(request, target, allow_publish=True):
    try:
        payload = _parse_config(request)
        config = target.validate(payload.get("config", payload))
    except ConfigError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    action = payload.get("action", "draft")
    if action == "publish" and not allow_publish:
        return JsonResponse({"ok": False, "error": "Your role cannot publish. Save a draft and ask a publisher to review it."}, status=403)
    if action == "publish":
        target.publish(request.user, config)
        audit.info("builder publish %s pk=%s v=%s by=%s", type(target.obj).__name__, target.obj.pk, target.obj.config_version, request.user.pk)
    else:
        target.obj.save_draft(config)
    return JsonResponse({"ok": True, "config": config, "warnings": seo_warnings(config), "version": target.obj.config_version,
                         "unpublished": target.obj.has_unpublished_changes, "action": action})


def preview_from_request(request, target):
    from apps.content.views import render_item, render_listing, render_page

    try:
        config = target.validate(_parse_config(request))
    except ConfigError as exc:
        return render(request, "dashboard/templates_manager/preview_error.html", {"error": str(exc)}, status=400)
    sample = request.POST.get("sample", "")
    if target.kind == "detail":
        qs = ContentItem.objects.select_related("content_type", "author")
        if target.content_type:
            qs = qs.filter(content_type=target.content_type)
        item = qs.filter(pk=sample).first() if sample.isdigit() else qs.order_by("-updated_at").first()
        if not item:
            return render(request, "dashboard/templates_manager/preview_error.html", {"error": "Create at least one record of this content type to preview the template."})
        return render_item(request, item, preview=True, config=config)
    if target.kind in ("listing", "category_landing"):
        ct, cat = target.content_type, None
        if sample.startswith("cat:"):
            cat = Category.objects.filter(pk=sample[4:]).select_related("content_type").first()
            ct = cat.content_type if cat else ct
        elif sample.startswith("type:"):
            ct = ContentTypeDefinition.objects.filter(pk=sample[5:]).first() or ct
        ct = ct or ContentTypeDefinition.objects.filter(is_public=True).first()
        if not ct:
            raise Http404
        return render_listing(request, ct, cat, preview=True, config=config, force_kind=target.kind)
    page = target.obj if target.is_page else DynamicPage.objects.filter(pk=sample).first() if sample.isdigit() else None
    if page is None:
        page = DynamicPage(title=target.label, summary="Preview of the page template with sample text.", is_homepage=target.kind == "homepage")
    return render_page(request, page, preview=True, config=config)


# ---------------------------------------------------------------- template views

class TemplatePerm(DashboardPermissionMixin):
    required_permissions = ("core.manage_templates",)


class TemplateList(DashListView):
    model = PageTemplate
    required_permissions = ("core.manage_templates",)
    template_name = "dashboard/templates_manager/list.html"
    title = "Template Builder"
    subtitle = "Each template is an ordered set of sections. Changes apply to every page or record that uses it once published."
    search_fields = ("name", "slug")
    filters = [("kind", "Kind", PageTemplate.Kind.choices, "kind")]
    create_url_name = "templates_manager:create"
    create_label = "New template"
    paginate_by = 50

    def base_queryset(self):
        return PageTemplate.objects.select_related("content_type", "config_published_by").order_by("kind", "content_type__position", "name")


class TemplateCreate(TemplatePerm, DashCreateView):
    model = PageTemplate
    form_class = PageTemplateForm
    title = "New template"
    list_url_name = "templates_manager:list"
    list_label = "Template Builder"
    success_message = "Template created. Add and arrange its sections below."

    def get_initial(self):
        return {"kind": self.request.GET.get("kind", "page")}

    def form_valid(self, form):
        if not form.cleaned_data.get("slug"):
            form.instance.slug = slugify(form.cleaned_data["name"])[:120]
        response = super().form_valid(form)
        from .defaults import fallback_config

        cfg = fallback_config(self.object.kind, self.object.content_type.slug if self.object.content_type else "")
        self.object.save_draft(cfg)
        return response

    def get_success_url(self):
        return reverse("templates_manager:builder", args=[self.object.pk])


class TemplateSettings(TemplatePerm, DashUpdateView):
    model = PageTemplate
    form_class = PageTemplateForm
    list_url_name = "templates_manager:list"
    list_label = "Template Builder"
    success_message = "Template settings saved."


class TemplateBuilder(TemplatePerm, View):
    def get(self, request, pk):
        return render_builder(request, template_target(get_object_or_404(PageTemplate.objects.select_related("content_type"), pk=pk)))


class TemplateSave(TemplatePerm, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        return save_from_request(request, template_target(get_object_or_404(PageTemplate, pk=pk)))


class TemplatePreview(TemplatePerm, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        return preview_from_request(request, template_target(get_object_or_404(PageTemplate.objects.select_related("content_type"), pk=pk)))


class TemplateRevisions(TemplatePerm, View):
    def get(self, request, pk):
        tpl = get_object_or_404(PageTemplate, pk=pk)
        crumbs = [("Dashboard", reverse("dashboard:home")), ("Template Builder", reverse("templates_manager:list")),
                  (tpl.name, reverse("templates_manager:builder", args=[pk])), ("Published versions", None)]
        return render(request, "dashboard/templates_manager/revisions.html",
                      {"tpl": tpl, "revisions": tpl.revisions.select_related("published_by")[:50], "breadcrumbs": crumbs})

    def post(self, request, pk):
        tpl = get_object_or_404(PageTemplate, pk=pk)
        rev = get_object_or_404(TemplateRevision, pk=request.POST.get("revision"), template=tpl)
        tpl.save_draft(rev.config)
        messages.success(request, f"Version {rev.version} loaded into the draft. Review it and publish to make it live.")
        return redirect("templates_manager:builder", pk=pk)


class TemplateDuplicate(TemplatePerm, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        tpl = get_object_or_404(PageTemplate, pk=pk)
        base = slugify(f"{tpl.slug}-copy")[:110]
        slug, n = base, 2
        while PageTemplate.objects.filter(slug=slug).exists():
            slug, n = f"{base}-{n}", n + 1
        copy = PageTemplate.objects.create(name=f"{tpl.name} (copy)", slug=slug, kind=tpl.kind, content_type=tpl.content_type,
                                           description=tpl.description, draft_config=tpl.draft_config or tpl.published_config)
        messages.success(request, "Template duplicated. Publish it and assign it where you need it.")
        return redirect("templates_manager:builder", pk=copy.pk)


class TemplateDelete(DashDeleteView):
    model = PageTemplate
    required_permissions = ("core.manage_templates",)
    list_url_name = "templates_manager:list"

    def check_object(self, obj):
        if obj.usage_count() or obj.is_default:
            messages.error(self.request, "This template is in use or is a default and cannot be deleted.")
            raise PermissionDenied("Template in use")
        return True
