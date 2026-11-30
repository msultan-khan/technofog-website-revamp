import mimetypes
import os

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from apps.analytics.models import ConversionEvent
from apps.content.rendering import record_view
from apps.core.antispam import rate_limited
from apps.core.models import Status
from apps.core.notifications import send_templated
from apps.leads.forms import PublicLeadForm
from apps.leads.services import create_lead
from apps.seo.utils import build_seo

from .models import LeadMagnet, LeadMagnetSubmission


def landing(request, slug):
    magnet = get_object_or_404(LeadMagnet.objects.select_related("form", "cover_image"), slug=slug, status=Status.PUBLISHED)
    crumbs = [("Home", "/"), (magnet.title, None)]
    context = {"magnet": magnet, "breadcrumbs": crumbs}
    if request.method == "POST":
        form = PublicLeadForm(request.POST, lead_form=magnet.form)
        if rate_limited(request, "lead", settings.LEAD_RATE_LIMIT_PER_HOUR):
            form.add_error(None, "We have received several requests from you already. Please try again later.")
        elif form.is_valid():
            if form.spam_detected:
                context.update(success=True, submission=None)
            else:
                with transaction.atomic():
                    lead = create_lead(form, request, conversion_kind=ConversionEvent.Kind.MAGNET, magnet=magnet)
                    sub = LeadMagnetSubmission.objects.create(
                        magnet=magnet, lead=lead, expires_at=timezone.now() + timezone.timedelta(hours=magnet.link_valid_hours))
                if magnet.email_link and magnet.file:
                    send_templated(f"Your download: {magnet.title}", "emails/magnet_link.txt", {"magnet": magnet, "submission": sub, "lead": lead},
                                   [lead.email])
                context.update(success=True, submission=sub)
            context["seo"] = build_seo(request, obj=magnet, title=magnet.success_title, noindex=True)
            return render(request, "frontend/lead_magnet.html", context)
    else:
        form = PublicLeadForm(lead_form=magnet.form, initial={"source_path": request.path})
        record_view(request, "lead_magnet")
    context["form"] = form
    context["seo"] = build_seo(request, obj=magnet, title=magnet.title, description=magnet.summary, image=magnet.cover_image,
                               breadcrumbs=crumbs)
    return render(request, "frontend/lead_magnet.html", context, status=400 if form.is_bound else 200)


@never_cache
def download(request, token):
    sub = LeadMagnetSubmission.objects.select_related("magnet").filter(token=token).first()
    if not sub or not sub.magnet.file or sub.magnet.status != Status.PUBLISHED:
        raise Http404("Download not found")
    if not sub.is_valid:
        return render(request, "frontend/download_expired.html", {"magnet": sub.magnet, "seo": build_seo(request, title="Link expired", noindex=True)},
                      status=410)
    LeadMagnetSubmission.objects.filter(pk=sub.pk).update(download_count=F("download_count") + 1, last_downloaded_at=timezone.now())
    ConversionEvent.objects.create(kind=ConversionEvent.Kind.DOWNLOAD, path=request.path[:500], magnet=sub.magnet, lead=sub.lead)
    f = sub.magnet.file
    ext = os.path.splitext(f.name)[1]
    name = (sub.magnet.file_name or sub.magnet.slug)
    if not name.lower().endswith(ext.lower()):
        name += ext
    response = FileResponse(f.open("rb"), as_attachment=True, filename=name,
                            content_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream")
    response["X-Robots-Tag"] = "noindex"
    return response
