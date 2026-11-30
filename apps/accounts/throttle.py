"""Login throttling keyed by email and by client IP, stored in the Django cache.

Use a shared cache (database cache or Redis) in production so the limit holds across workers.
"""
import hashlib

from django.conf import settings
from django.core.cache import cache


def _key(kind, value):
    digest = hashlib.sha256(value.lower().encode()).hexdigest()[:32]
    return f"login-fail:{kind}:{digest}"


def _keys(email, ip):
    keys = []
    if email:
        keys.append(_key("email", email))
    if ip:
        keys.append(_key("ip", ip))
    return keys


def is_locked(email, ip):
    limit = settings.LOGIN_MAX_FAILURES
    # The IP limit is higher so a shared office IP is not blocked by one user.
    email_key, ip_key = _key("email", email or ""), _key("ip", ip or "")
    return cache.get(email_key, 0) >= limit or cache.get(ip_key, 0) >= limit * 4


def register_failure(email, ip):
    for key in _keys(email, ip):
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, settings.LOGIN_LOCKOUT_SECONDS)


def reset(email, ip):
    cache.delete(_key("email", email or ""))
