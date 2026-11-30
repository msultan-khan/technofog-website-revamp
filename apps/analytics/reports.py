from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.leads.models import Lead

from .models import ConversionEvent, PageView


def day_series(qs, field, days, distinct=None):
    start = timezone.localdate() - timedelta(days=days - 1)
    rows = (qs.filter(**{f"{field}__date__gte": start}).annotate(d=TruncDate(field)).values("d")
            .annotate(n=Count(distinct, distinct=True) if distinct else Count("id")))
    by_day = {r["d"]: r["n"] for r in rows}
    labels, values = [], []
    for i in range(days):
        d = start + timedelta(days=i)
        labels.append(d.strftime("%b %d"))
        values.append(by_day.get(d, 0))
    return labels, values


def overview(days=30):
    since = timezone.now() - timedelta(days=days)
    views = PageView.objects.filter(created_at__gte=since)
    labels, pv = day_series(PageView.objects.all(), "created_at", days)
    _, uv = day_series(PageView.objects.all(), "created_at", days, distinct="visitor_hash")
    _, leads_series = day_series(Lead.objects.all(), "created_at", days)
    leads = Lead.objects.filter(created_at__gte=since)
    conv = ConversionEvent.objects.filter(created_at__gte=since)
    total_views = views.count()
    visitors = views.values("visitor_hash").distinct().count()
    lead_count = leads.count()
    magnet_views = views.filter(kind="lead_magnet").count()
    magnet_signups = conv.filter(kind="magnet").count()
    return {
        "days": days, "labels": labels, "pageviews": pv, "visitors": uv, "leads_series": leads_series,
        "total_views": total_views, "unique_visitors": visitors, "lead_count": lead_count,
        "conversion_rate": round(lead_count / visitors * 100, 2) if visitors else 0,
        "top_pages": list(views.values("path").annotate(n=Count("id")).order_by("-n")[:10]),
        "landing_pages": list(views.filter(is_landing=True).values("path").annotate(n=Count("id")).order_by("-n")[:10]),
        "top_content": list(views.filter(content_item__isnull=False).values("content_item__title", "content_item__content_type__singular_name", "path")
                            .annotate(n=Count("id")).order_by("-n")[:10]),
        "referrers": list(views.exclude(referrer_domain="").values("referrer_domain").annotate(n=Count("id")).order_by("-n")[:10]),
        "leads_by_status": list(leads.values("status").annotate(n=Count("id")).order_by("status")),
        "leads_by_type": list(leads.values("inquiry_type").annotate(n=Count("id")).order_by("-n")),
        "forms": list(conv.filter(kind__in=["lead", "magnet"]).values("form__name").annotate(n=Count("id")).order_by("-n")[:10]),
        "magnets": list(conv.filter(kind__in=["magnet", "download"]).values("magnet__title", "kind").annotate(n=Count("id")).order_by("magnet__title")),
        "magnet_views": magnet_views, "magnet_signups": magnet_signups,
        "magnet_rate": round(magnet_signups / magnet_views * 100, 1) if magnet_views else 0,
        "comments": conv.filter(kind="comment").count(),
    }
