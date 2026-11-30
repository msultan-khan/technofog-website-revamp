from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from apps.dashboard.mixins import DashboardPermissionMixin

from .forms import SEOSettingsForm
from .models import SEOSettings
from .views import sitemap_entries


class SEOSettingsView(DashboardPermissionMixin, View):
    required_permissions = ("core.manage_seo",)

    def render_page(self, request, form):
        from apps.cms.models import ContentItem
        from apps.core.models import Status

        missing = ContentItem.objects.filter(status=Status.PUBLISHED, content_type__is_public=True, content_type__supports_seo=True,
                                             meta_description="", summary="").select_related("content_type")[:20]
        return render(request, "dashboard/seo/settings.html", {
            "form": form, "fieldsets": [(lbl, [form[n] for n in names]) for lbl, names in form.FIELDSETS],
            "sitemap_count": len(sitemap_entries()), "missing_descriptions": missing,
            "breadcrumbs": [("Dashboard", reverse("dashboard:home")), ("SEO Settings", None)],
        })

    def get(self, request):
        return self.render_page(request, SEOSettingsForm(instance=SEOSettings.load()))

    def post(self, request):
        form = SEOSettingsForm(request.POST, instance=SEOSettings.load())
        if form.is_valid():
            form.save()
            from django.core.cache import cache

            cache.clear()  # sitemap and page caches pick up the change immediately
            messages.success(request, "SEO settings saved.")
            return redirect("seo:settings")
        return self.render_page(request, form)
