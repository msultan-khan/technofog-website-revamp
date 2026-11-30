"""Default role definitions and their synchronisation.

Permissions are referenced as "app_label.codename". Codenames that do not exist yet (because the
module ships in a later phase) are skipped and granted automatically after that phase's migration.
Removals made by administrators are respected: a default is only ever applied once per role.
"""
import logging

from django.contrib.auth.models import Group, Permission
from django.db import transaction

logger = logging.getLogger("apps.accounts")

SUPER_ADMIN = "super-administrator"
ADMIN = "administrator"
CONTENT_MANAGER = "content-manager"
EDITOR = "editor"
AUTHOR = "author"
LEAD_MANAGER = "lead-manager"


def _crud(app, model, actions=("view", "add", "change", "delete")):
    return [f"{app}.{a}_{model}" for a in actions]


CONTENT_MODELS = [("cms", "contentitem"), ("pages", "dynamicpage"), ("categories", "category"), ("categories", "tag")]

DEFAULT_ROLES = {
    SUPER_ADMIN: {
        "name": "Super Administrator",
        "description": "Complete system access, including users, roles, settings, templates and content types.",
        "all_permissions": True,
        "position": 10,
    },
    ADMIN: {
        "name": "Administrator",
        "description": "Manages content, categories, navigation, media, SEO and leads. Templates can be granted.",
        "position": 20,
        "permissions": [
            "core.view_dashboard", "core.publish_content", "core.review_content", "core.manage_all_content",
            "core.manage_navigation", "core.manage_media", "core.manage_seo", "core.manage_leads",
            "core.manage_lead_forms", "core.view_analytics", "core.moderate_comments",
            *[p for app, m in CONTENT_MODELS for p in _crud(app, m)],
            *_crud("leads", "lead"), *_crud("media_library", "mediaasset"),
        ],
    },
    CONTENT_MANAGER: {
        "name": "Content Manager",
        "description": "Creates and edits pages, blogs and resources, uploads media, manages categories.",
        "position": 30,
        "permissions": [
            "core.view_dashboard", "core.publish_content", "core.review_content", "core.manage_all_content",
            "core.manage_media", "core.moderate_comments",
            *[p for app, m in CONTENT_MODELS for p in _crud(app, m)],
            *_crud("media_library", "mediaasset"),
        ],
    },
    EDITOR: {
        "name": "Editor",
        "description": "Edits assigned content and submits it for review. Cannot publish unless authorised.",
        "position": 40,
        "permissions": [
            "core.view_dashboard", "cms.view_contentitem", "cms.change_contentitem",
            "media_library.view_mediaasset", "media_library.add_mediaasset",
        ],
    },
    AUTHOR: {
        "name": "Author",
        "description": "Creates and manages their own content. Cannot modify other users' content.",
        "position": 50,
        "permissions": [
            "core.view_dashboard", "cms.view_contentitem", "cms.add_contentitem", "cms.change_contentitem", "cms.delete_contentitem",
            "media_library.view_mediaasset", "media_library.add_mediaasset",
        ],
    },
    LEAD_MANAGER: {
        "name": "Sales / Lead Manager",
        "description": "Views assigned leads, updates statuses, adds notes and manages follow-ups.",
        "position": 60,
        "permissions": ["core.view_dashboard", "core.manage_assigned_leads", "leads.view_lead", "leads.change_lead"],
    },
}


def _resolve(perm_strings, using):
    found = []
    for item in perm_strings:
        app_label, codename = item.split(".", 1)
        perm = (
            Permission.objects.using(using)
            .filter(content_type__app_label=app_label, codename=codename)
            .first()
        )
        if perm:
            found.append(perm)
    return found


@transaction.atomic
def sync_default_roles(using="default"):
    """Create missing system roles and grant default permissions not yet applied. Idempotent."""
    from django.db import connections

    from .models import AppliedRoleDefault, RoleProfile

    tables = connections[using].introspection.table_names()
    if RoleProfile._meta.db_table not in tables or AppliedRoleDefault._meta.db_table not in tables:
        return  # accounts not migrated yet; the next post_migrate will run again

    for key, spec in DEFAULT_ROLES.items():
        profile = RoleProfile.objects.using(using).select_related("group").filter(key=key).first()
        if profile is None:
            group, _ = Group.objects.using(using).get_or_create(name=spec["name"])
            profile = RoleProfile.objects.using(using).create(
                group=group, key=key, description=spec["description"], is_system=True, position=spec["position"]
            )
        group = profile.group

        if spec.get("all_permissions"):
            group.permissions.set(Permission.objects.using(using).all())
            continue

        applied = set(
            AppliedRoleDefault.objects.using(using).filter(role_key=key).values_list("permission_id", flat=True)
        )
        new = [p for p in _resolve(spec["permissions"], using) if p.pk not in applied]
        if new:
            group.permissions.add(*new)
            AppliedRoleDefault.objects.using(using).bulk_create(
                [AppliedRoleDefault(role_key=key, permission=p) for p in new], ignore_conflicts=True
            )
            logger.info("Granted %s default permission(s) to role %s", len(new), spec["name"])


def reset_role_to_defaults(profile):
    """Restore a system role's permissions to the shipped defaults (administrator action)."""
    from .models import AppliedRoleDefault

    spec = DEFAULT_ROLES[profile.key]
    if spec.get("all_permissions"):
        profile.group.permissions.set(Permission.objects.all())
        return
    perms = _resolve(spec["permissions"], "default")
    profile.group.permissions.set(perms)
    AppliedRoleDefault.objects.filter(role_key=profile.key).delete()
    AppliedRoleDefault.objects.bulk_create([AppliedRoleDefault(role_key=profile.key, permission=p) for p in perms])


def super_admin_group():
    from .models import RoleProfile

    profile = RoleProfile.objects.select_related("group").filter(key=SUPER_ADMIN).first()
    return profile.group if profile else None
