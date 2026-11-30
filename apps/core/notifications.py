"""Outbound email. Failures are logged, never shown to visitors and never block a submission."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger("apps.notifications")


def send_templated(subject, template, context, recipients):
    recipients = [r for r in recipients if r]
    if not recipients:
        return False
    try:
        body = render_to_string(template, {**context, "SITE_URL": settings.SITE_URL})
        send_mail(subject[:200], body, settings.DEFAULT_FROM_EMAIL, recipients, fail_silently=False)
        return True
    except Exception:
        logger.exception("Email '%s' to %s failed", subject, recipients)
        return False
