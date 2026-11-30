from django.db import transaction

from apps.analytics.models import ConversionEvent
from apps.core.models import SiteSettings
from apps.core.notifications import send_templated

from .models import LeadAssignment, LeadNote


@transaction.atomic
def create_lead(form, request, conversion_kind=ConversionEvent.Kind.LEAD, magnet=None):
    lead = form.to_lead(request)
    lead.save()
    ConversionEvent.objects.create(kind=conversion_kind, path=lead.source_path, lead=lead, form=lead.form, magnet=magnet)
    transaction.on_commit(lambda: notify_new_lead(lead))
    return lead


def notify_new_lead(lead):
    site = SiteSettings.load()
    recipients = lead.form.notification_list if lead.form else site.notification_list
    send_templated(f"New lead: {lead.name or lead.email} ({lead.get_inquiry_type_display()})", "emails/new_lead.txt",
                   {"lead": lead, "site": site}, recipients)


def assign_lead(lead, user, by):
    if lead.assigned_to_id == (user.pk if user else None):
        return False
    lead.assigned_to = user
    lead.save(update_fields=["assigned_to", "updated_at"])
    LeadAssignment.objects.create(lead=lead, assigned_to=user, assigned_by=by)
    LeadNote.objects.create(lead=lead, author=by, is_system=True,
                            body=f"Assigned to {user} by {by}." if user else f"Unassigned by {by}.")
    if user and user.email and user != by:
        send_templated(f"Lead assigned to you: {lead.name or lead.email}", "emails/lead_assigned.txt", {"lead": lead, "user": user}, [user.email])
    return True
