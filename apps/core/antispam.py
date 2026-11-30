"""Spam protection for public forms: honeypot, minimum fill time (signed timestamp) and per-visitor rate limits."""
import time

from django import forms
from django.conf import settings
from django.core import signing
from django.core.cache import cache

from apps.cms.models import hash_ip

SALT = "public-form-ts"


def client_ip(request):
    # REMOTE_ADDR only. Behind a proxy, configure the proxy to set it (or use a trusted middleware); X-Forwarded-For is spoofable.
    return request.META.get("REMOTE_ADDR", "") if request else ""


def new_timestamp():
    return signing.dumps(int(time.time()), salt=SALT)


class AntiSpamMixin(forms.Form):
    website = forms.CharField(required=False, label="Leave this field empty", widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}))
    ts = forms.CharField(required=False, widget=forms.HiddenInput)

    spam_detected = False

    def init_antispam(self):
        if not self.is_bound:
            self.fields["ts"].initial = new_timestamp()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("website"):
            self.spam_detected = True
        try:
            started = signing.loads(cleaned.get("ts") or "", salt=SALT, max_age=60 * 60 * 24)
            if time.time() - started < settings.FORM_MIN_SECONDS:
                self.spam_detected = True
        except signing.BadSignature:
            raise forms.ValidationError("This form has expired. Please reload the page and try again.")
        return cleaned


def rate_limited(request, bucket, limit_per_hour):
    key = f"rl:{bucket}:{hash_ip(client_ip(request))}"
    count = cache.get(key, 0)
    if count >= limit_per_hour:
        return True
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, 3600)
    return False
