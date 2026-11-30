from django.conf import settings
from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.analytics.models import ConversionEvent
from apps.core.antispam import client_ip, rate_limited
from apps.core.models import SiteSettings
from apps.core.notifications import send_templated

from .forms import PublicCommentForm
from .models import Comment, hash_ip
from .queries import published_items


@require_POST
def post_comment(request, item_id):
    item = get_object_or_404(published_items().select_related("content_type"), pk=item_id)
    site = SiteSettings.load()
    if not (site.comments_enabled and item.content_type.supports_comments and item.allow_comments):
        raise Http404("Comments are closed")
    ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    back = f"{item.get_absolute_url()}#comments"
    if rate_limited(request, "comment", settings.COMMENT_RATE_LIMIT_PER_HOUR):
        msg = "You have posted several comments recently. Please try again later."
        if ajax:
            return JsonResponse({"ok": False, "errors": {"__all__": [msg]}}, status=429)
        messages.error(request, msg)
        return redirect(back)
    form = PublicCommentForm(request.POST)
    if not form.is_valid():
        if ajax:
            return JsonResponse({"ok": False, "errors": {k: [str(e) for e in v] for k, v in form.errors.items()}}, status=400)
        for errs in form.errors.values():
            messages.error(request, errs[0])
        return redirect(back)
    if form.spam_detected:
        msg = "Thank you. Your comment has been received."
        return JsonResponse({"ok": True, "message": msg, "pending": True}) if ajax else (messages.success(request, msg) or redirect(back))
    parent = None
    if form.cleaned_data.get("parent"):
        parent = item.comments.filter(pk=form.cleaned_data["parent"], status=Comment.Status.APPROVED, parent__isnull=True).first()
    status = Comment.Status.PENDING if site.comments_require_approval else Comment.Status.APPROVED
    comment = Comment.objects.create(
        item=item, parent=parent, name=form.cleaned_data["name"], email=form.cleaned_data["email"], body=form.cleaned_data["body"],
        status=status, ip_hash=hash_ip(client_ip(request)), user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
        moderated_at=timezone.now() if status == Comment.Status.APPROVED else None,
    )
    ConversionEvent.objects.create(kind=ConversionEvent.Kind.COMMENT, path=item.get_absolute_url())
    if status == Comment.Status.PENDING:
        send_templated(f"New comment awaiting approval on '{item.title}'", "emails/new_comment.txt", {"comment": comment, "item": item},
                       site.notification_list)
        msg = "Thank you. Your comment will appear after it has been reviewed."
    else:
        msg = "Thank you. Your comment has been published."
    if ajax:
        return JsonResponse({"ok": True, "message": msg, "pending": status == Comment.Status.PENDING,
                             "comment": {"name": comment.name, "body": comment.body, "date": comment.created_at.strftime("%b %d, %Y")}})
    messages.success(request, msg)
    return redirect(back)
