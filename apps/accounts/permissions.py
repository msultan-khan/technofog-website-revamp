"""Rules that stop privilege escalation in user and role management."""
from django.contrib.auth.models import Group, Permission

from .roles import SUPER_ADMIN

HIDDEN_APP_LABELS = {"admin", "contenttypes", "sessions", "auth", "accounts"}


def is_super_admin(user):
    return bool(user and user.is_authenticated and user.is_active and user.is_super_administrator)


def user_permission_ids(user):
    if is_super_admin(user):
        return set(Permission.objects.values_list("pk", flat=True))
    direct = set(user.user_permissions.values_list("pk", flat=True))
    via_groups = set(Permission.objects.filter(group__user=user).values_list("pk", flat=True))
    return direct | via_groups


def assignable_roles(actor):
    """Roles the actor may grant: all for a Super Administrator, otherwise only roles whose
    permissions the actor already holds, and never the Super Administrator role."""
    groups = Group.objects.select_related("role_profile").prefetch_related("permissions").order_by("name")
    if is_super_admin(actor):
        return groups
    held = user_permission_ids(actor)
    allowed = [
        g.pk
        for g in groups
        if getattr(getattr(g, "role_profile", None), "key", None) != SUPER_ADMIN
        and {p.pk for p in g.permissions.all()} <= held
    ]
    return groups.filter(pk__in=allowed)


def grantable_permissions(actor):
    qs = Permission.objects.exclude(content_type__app_label__in=HIDDEN_APP_LABELS).select_related("content_type")
    if is_super_admin(actor):
        return qs
    return qs.filter(pk__in=user_permission_ids(actor))


def can_manage_user(actor, target):
    """Only a Super Administrator may change a Super Administrator account."""
    if target.is_super_administrator and not is_super_admin(actor):
        return False
    return True


def active_super_admin_count(exclude_pk=None):
    from .models import CustomUser

    qs = CustomUser.objects.filter(is_active=True).filter(groups__role_profile__key=SUPER_ADMIN)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs.distinct().count()
