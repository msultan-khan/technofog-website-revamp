from django.db.models import Q
from django.utils import timezone

from apps.core.models import Status


def published_items(content_type=None):
    from .models import ContentItem

    qs = ContentItem.objects.filter(status=Status.PUBLISHED).filter(Q(published_at__isnull=True) | Q(published_at__lte=timezone.now()))
    if content_type is not None:
        qs = qs.filter(content_type=content_type)
    return qs


def sort_items(qs, sort):
    return {
        "latest": qs.order_by("-published_at", "-created_at"),
        "oldest": qs.order_by("published_at", "created_at"),
        "featured": qs.order_by("-is_featured", "position", "-published_at"),
        "position": qs.order_by("position", "title"),
        "title": qs.order_by("title"),
    }.get(sort, qs)
