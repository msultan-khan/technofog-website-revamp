from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.antispam import rate_limited
from apps.seo.utils import build_seo

from .forms import PublicLeadForm
from .models import LeadForm
from .services import create_lead


def _wants_json(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")


@require_POST
def submit(request, slug):
    lead_form = get_object_or_404(LeadForm.objects.prefetch_related("fields"), slug=slug, is_active=True)
    form = PublicLeadForm(request.POST, lead_form=lead_form)
    ajax = _wants_json(request)
    if rate_limited(request, "lead", settings.LEAD_RATE_LIMIT_PER_HOUR):
        msg = "We have received several requests from you already. Please try again later or contact us by email."
        if ajax:
            return JsonResponse({"ok": False, "errors": {"__all__": [msg]}}, status=429)
        return render(request, "frontend/lead_result.html", {"lead_form": lead_form, "form": form, "error": msg,
                                                             "seo": build_seo(request, title=lead_form.title or lead_form.name, noindex=True)}, status=429)
    if not form.is_valid():
        if ajax:
            return JsonResponse({"ok": False, "errors": {k: [str(e) for e in v] for k, v in form.errors.items()}}, status=400)
        return render(request, "frontend/lead_result.html", {"lead_form": lead_form, "form": form,
                                                             "seo": build_seo(request, title=lead_form.title or lead_form.name, noindex=True)}, status=400)
    if not form.spam_detected:
        create_lead(form, request)
    redirect_url = lead_form.redirect_url or ""
    if ajax:
        return JsonResponse({"ok": True, "message": lead_form.success_message, "redirect": redirect_url})
    if redirect_url:
        return redirect(redirect_url)
    return render(request, "frontend/lead_result.html", {"lead_form": lead_form, "success": True,
                                                         "seo": build_seo(request, title="Thank you", noindex=True)})
