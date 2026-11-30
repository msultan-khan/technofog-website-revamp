from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from apps.dashboard.mixins import DashboardPermissionMixin

from .forms import SiteSettingsForm
from .models import SiteSettings


class WebsiteSettingsView(DashboardPermissionMixin, View):
    required_permissions = ("core.manage_settings",)

    def render_page(self, request, form):
        return render(request, "dashboard/generic/form.html", {
            "form": form, "title": "Website Settings", "cancel_url": reverse("dashboard:home"), "multipart": False,
            "subtitle": "Branding, contact details, social links, comments and analytics. Changes apply immediately.",
            "fieldsets": [(lbl, [form[n] for n in names]) for lbl, names in form.FIELDSETS],
            "breadcrumbs": [("Dashboard", reverse("dashboard:home")), ("Website Settings", None)],
        })

    def get(self, request):
        return self.render_page(request, SiteSettingsForm(instance=SiteSettings.load()))

    def post(self, request):
        form = SiteSettingsForm(request.POST, instance=SiteSettings.objects.get_or_create(pk=1)[0])
        if form.is_valid():
            form.save()
            messages.success(request, "Website settings saved.")
            return redirect("core:settings")
        messages.error(request, "Please correct the highlighted fields.")
        return self.render_page(request, form)
