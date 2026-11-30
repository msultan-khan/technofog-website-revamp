import logging

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import CustomUser, UserProfile

security_log = logging.getLogger("security")


@receiver(post_save, sender=CustomUser)
def ensure_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)


def _ip(request):
    return request.META.get("REMOTE_ADDR", "-") if request else "-"


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    security_log.info("login success user_id=%s ip=%s", user.pk, _ip(request))


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    security_log.info("logout user_id=%s ip=%s", getattr(user, "pk", None), _ip(request))


@receiver(user_login_failed)
def log_failed(sender, credentials, request=None, **kwargs):
    # Never log the password; log only a truncated username.
    username = (credentials or {}).get("username", "")[:3]
    security_log.warning("login failed username_prefix=%s*** ip=%s", username, _ip(request))
