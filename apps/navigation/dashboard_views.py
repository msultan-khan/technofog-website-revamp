from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from apps.dashboard.generic import Col, DashCreateView, DashDeleteView, DashListView, audit
from apps.dashboard.mixins import DashboardPermissionMixin

from .forms import NavigationItemFormSet, NavigationMenuForm
from .menus import invalidate
from .models import NavigationMenu


class MenuList(DashListView):
    model = NavigationMenu
    required_permissions = ("core.manage_navigation",)
    title = "Navigation"
    subtitle = "Menus are built from pages, content types, categories and links. Unpublished targets are hidden automatically."
    create_url_name = "navigation:create"
    create_label = "New menu"
    edit_url_name = "navigation:edit"
    delete_url_name = "navigation:delete"
    columns = [Col("Menu", "name", link=True), Col("Location", "get_location_display"), Col("Items", "n", css="text-center"),
               Col("Active", lambda o: "Yes" if o.is_active else "No")]

    def base_queryset(self):
        return NavigationMenu.objects.annotate(n=Count("items"))


class MenuCreate(DashCreateView):
    model = NavigationMenu
    form_class = NavigationMenuForm
    required_permissions = ("core.manage_navigation",)
    list_url_name = "navigation:list"
    list_label = "Navigation"
    title = "New menu"

    def get_success_url(self):
        return reverse("navigation:edit", args=[self.object.pk])


class MenuEditor(DashboardPermissionMixin, View):
    required_permissions = ("core.manage_navigation",)
    template_name = "dashboard/navigation/menu_form.html"

    def render_page(self, request, menu, form, formset):
        crumbs = [("Dashboard", reverse("dashboard:home")), ("Navigation", reverse("navigation:list")), (menu.name, None)]
        return render(request, self.template_name, {"menu": menu, "form": form, "formset": formset, "breadcrumbs": crumbs})

    def get(self, request, pk):
        menu = get_object_or_404(NavigationMenu, pk=pk)
        return self.render_page(request, menu, NavigationMenuForm(instance=menu), NavigationItemFormSet(instance=menu, prefix="items"))

    @transaction.atomic
    def post(self, request, pk):
        menu = get_object_or_404(NavigationMenu, pk=pk)
        form = NavigationMenuForm(request.POST, instance=menu)
        formset = NavigationItemFormSet(request.POST, instance=menu, prefix="items")
        if form.is_valid() and formset.is_valid():
            form.save()
            formset.save()
            invalidate()
            audit.info("menu saved pk=%s by=%s", menu.pk, request.user.pk)
            messages.success(request, "Menu saved.")
            return redirect("navigation:edit", pk=menu.pk)
        messages.error(request, "Please correct the highlighted rows.")
        return self.render_page(request, menu, form, formset)


class MenuDelete(DashDeleteView):
    model = NavigationMenu
    required_permissions = ("core.manage_navigation",)
    list_url_name = "navigation:list"
