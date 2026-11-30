"""Reusable dashboard list / create / update / delete views. Permissions are enforced in dispatch for every request."""
import logging

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import ProtectedError, Q
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from .mixins import DashboardPermissionMixin

audit = logging.getLogger("security")


class Col:
    """A list column. `value` is an attribute name or a callable(obj)."""

    def __init__(self, label, value, link=False, badge=None, css="", sort=None):
        self.label, self.value, self.link, self.badge, self.css, self.sort = label, value, link, badge, css, sort

    def render(self, obj):
        v = self.value(obj) if callable(self.value) else obj
        if not callable(self.value):
            for part in self.value.split("."):
                v = getattr(v, part, "") if v is not None else ""
                if callable(v) and not hasattr(v, "all"):
                    v = v()
        return v


class Crumbs:
    def breadcrumbs(self, *trail):
        return [("Dashboard", reverse("dashboard:home")), *trail]


class DashListView(Crumbs, DashboardPermissionMixin, ListView):
    template_name = "dashboard/generic/list.html"
    paginate_by = 25
    columns: list = []
    search_fields: tuple = ()
    filters: list = []  # [(param, label, [(value, label)], lookup)]
    sorts: dict = {}
    default_sort = None
    title = ""
    subtitle = ""
    create_url_name = None
    create_label = "Add new"
    create_permission = None
    edit_url_name = None
    delete_url_name = None
    delete_permission = None
    empty_message = "Nothing here yet."
    row_actions: list = []  # [(label, url_name, icon)]

    def base_queryset(self):
        return super().get_queryset()

    def get_queryset(self):
        qs = self.base_queryset()
        q = self.request.GET.get("q", "").strip()
        if q and self.search_fields:
            cond = Q()
            for f in self.search_fields:
                cond |= Q(**{f"{f}__icontains": q})
            qs = qs.filter(cond)
        for param, _label, choices, lookup in self.get_filters():
            if lookup is None:
                continue  # handled by the subclass
            val = self.request.GET.get(param, "")
            if val and val in {str(c[0]) for c in choices}:
                qs = qs.filter(**{lookup: val})
        sort = self.request.GET.get("sort") or self.default_sort
        if sort and sort.lstrip("-") in self.sorts:
            field = self.sorts[sort.lstrip("-")]
            qs = qs.order_by(f"-{field}" if sort.startswith("-") else field)
        return qs.distinct() if self.search_fields else qs

    def get_filters(self):
        return self.filters

    def url_kwargs(self, obj):
        return {"pk": obj.pk}

    def list_kwargs(self):
        return {}

    def can_create(self):
        return self.create_url_name and (not self.create_permission or self.request.user.has_perm(self.create_permission))

    def can_delete(self, obj):
        return self.delete_url_name and (not self.delete_permission or self.request.user.has_perm(self.delete_permission))

    def edit_url(self, obj):
        return reverse(self.edit_url_name, kwargs=self.url_kwargs(obj)) if self.edit_url_name else ""

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        rows = []
        for obj in ctx["object_list"]:
            rows.append({
                "obj": obj,
                "cells": [(c, c.render(obj)) for c in self.columns],
                "edit_url": self.edit_url(obj),
                "delete_url": reverse(self.delete_url_name, kwargs=self.url_kwargs(obj)) if self.can_delete(obj) else "",
                "actions": [(label, reverse(name, kwargs=self.url_kwargs(obj)), icon) for label, name, icon in self.row_actions],
            })
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx.update(
            rows=rows, columns=self.columns, title=self.title, subtitle=self.subtitle, empty_message=self.empty_message,
            create_url=reverse(self.create_url_name, kwargs=self.list_kwargs()) if self.can_create() else "",
            create_label=self.create_label, filters=[(p, label, choices, self.request.GET.get(p, "")) for p, label, choices, _ in self.get_filters()],
            q=self.request.GET.get("q", ""), has_search=bool(self.search_fields), querystring=params.urlencode(),
            sorts=self.sorts, current_sort=self.request.GET.get("sort") or self.default_sort or "",
            breadcrumbs=self.breadcrumbs((self.title, None)),
        )
        return ctx


class FormContextMixin(Crumbs):
    template_name = "dashboard/generic/form.html"
    title = ""
    list_url_name = None
    list_label = ""
    success_message = "Saved."
    cancel_url = None

    def list_kwargs(self):
        return {}

    def get_list_url(self):
        return reverse(self.list_url_name, kwargs=self.list_kwargs()) if self.list_url_name else reverse("dashboard:home")

    def get_success_url(self):
        return self.get_list_url()

    def get_title(self):
        return self.title or (f"Edit {self.object}" if getattr(self, "object", None) and self.object.pk else "Add new")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        form = ctx["form"]
        fieldsets = getattr(form, "FIELDSETS", None) or [("", list(form.fields))]
        ctx.update(
            title=self.get_title(), cancel_url=self.cancel_url or self.get_list_url(),
            fieldsets=[(label, [form[n] for n in names if n in form.fields]) for label, names in fieldsets],
            breadcrumbs=self.breadcrumbs((self.list_label or self.title, self.get_list_url()), (self.get_title(), None)),
        )
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        audit.info("%s saved pk=%s by=%s", form.instance._meta.label, form.instance.pk, self.request.user.pk)
        messages.success(self.request, self.success_message)
        return response


class DashCreateView(FormContextMixin, DashboardPermissionMixin, CreateView):
    pass


class DashUpdateView(FormContextMixin, DashboardPermissionMixin, UpdateView):
    pass


class DashDeleteView(DashboardPermissionMixin, View):
    """POST-only delete with protection messages. Subclasses set model, required_permissions, list_url_name."""

    http_method_names = ["post"]
    model = None
    list_url_name = None

    def get_object(self):
        return get_object_or_404(self.model, pk=self.kwargs["pk"])

    def check_object(self, obj):
        return True

    def list_kwargs(self, obj):
        return {}

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        if not self.check_object(obj):
            raise PermissionDenied
        label = str(obj)
        try:
            obj.delete()
        except ProtectedError:
            messages.error(request, f"'{label}' is still in use and cannot be deleted. Remove the references first.")
            return redirect(request.META.get("HTTP_REFERER") or reverse(self.list_url_name, kwargs=self.list_kwargs(obj)))
        audit.info("%s deleted '%s' by=%s", self.model._meta.label, label, request.user.pk)
        messages.success(request, f"'{label}' has been deleted.")
        return HttpResponseRedirect(reverse(self.list_url_name, kwargs=self.list_kwargs(obj)))
