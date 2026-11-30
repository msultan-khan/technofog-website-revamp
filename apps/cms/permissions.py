"""Object-level content rules (ARCHITECTURE.md R8). Model permissions say what a role may do;
these functions say on which records. Every content view and queryset goes through them."""
from django.db.models import Q

from apps.core.models import Status


def can_manage_all(user):
    return user.has_perm("core.manage_all_content")


def can_publish(user):
    return user.has_perm("core.publish_content")


def editable_items(user, qs):
    """Records the user may open for editing."""
    if can_manage_all(user):
        return qs
    return qs.filter(Q(author=user) | Q(created_by=user) | Q(assigned_editor=user))


def can_edit_item(user, item):
    if not user.has_perm("cms.change_contentitem"):
        return False
    if not can_manage_all(user) and not (item.author_id == user.pk or item.created_by_id == user.pk or item.assigned_editor_id == user.pk):
        return False
    # Without publishing rights, live or archived content is read-only so edits cannot bypass review.
    if not can_publish(user) and item.status in (Status.PUBLISHED, Status.ARCHIVED):
        return False
    return True


def can_delete_item(user, item):
    if not user.has_perm("cms.delete_contentitem"):
        return False
    if can_manage_all(user):
        return True
    return item.created_by_id == user.pk and item.status in (Status.DRAFT, Status.PENDING)


def allowed_statuses(user, item=None):
    if can_publish(user):
        return [Status.DRAFT, Status.PENDING, Status.PUBLISHED, Status.ARCHIVED]
    return [Status.DRAFT, Status.PENDING]
