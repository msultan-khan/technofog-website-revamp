"""Lead capture: configurable forms, stored submissions, pipeline status, assignment, notes."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models

key_validator = RegexValidator(r"^[a-z][a-z0-9_]{0,48}$", "Start with a letter; use lowercase letters, numbers and underscores.")


class LeadForm(models.Model):
    class Purpose(models.TextChoices):
        GENERAL = "general", "General inquiry"
        CONSULTATION = "consultation", "Request a consultation"
        ZOHO_CRM = "zoho_crm", "Zoho CRM consultation"
        MENTORSHIP = "mentorship", "Business mentorship"
        PROJECT = "project", "Project inquiry"
        SERVICE = "service", "Service inquiry"
        ASSESSMENT = "assessment", "Free business assessment"
        WEBSITE_AUDIT = "website_audit", "Website audit request"
        LEAD_MAGNET = "lead_magnet", "Lead magnet download"
        NEWSLETTER = "newsletter", "Newsletter subscription"

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=80, unique=True)
    purpose = models.CharField(max_length=20, choices=Purpose.choices, default=Purpose.GENERAL)
    title = models.CharField(max_length=150, blank=True, help_text="Shown above the form.")
    intro = models.TextField(blank=True, max_length=600)
    submit_label = models.CharField(max_length=60, default="Send request")
    success_message = models.TextField(default="Thank you. Our team will contact you within one business day.", max_length=600)
    redirect_url = models.CharField(max_length=300, blank=True, help_text="Optional thank-you page path, for example /thank-you/.")
    consent_required = models.BooleanField(default=True)
    consent_text = models.CharField(max_length=400, default="I agree that my details are stored to respond to my request, as described in the Privacy Policy.")
    notify_emails = models.TextField(blank=True, help_text="One email per line. Empty uses the website settings list.")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def notification_list(self):
        own = [e.strip() for e in self.notify_emails.splitlines() if e.strip()]
        if own:
            return own
        from apps.core.models import SiteSettings

        return SiteSettings.load().notification_list


class LeadFormField(models.Model):
    class FieldType(models.TextChoices):
        TEXT = "text", "Short text"
        EMAIL = "email", "Email"
        PHONE = "phone", "Phone"
        TEXTAREA = "textarea", "Long text"
        SELECT = "select", "Dropdown"
        RADIO = "radio", "Single choice (radio)"
        CHECKBOXES = "checkboxes", "Multiple choice"
        CHECKBOX = "checkbox", "Checkbox"
        NUMBER = "number", "Number"
        DATE = "date", "Date"
        TIME = "time", "Time"
        URL = "url", "Website URL"
        SERVICE = "service", "Service (from published services)"

    class MapsTo(models.TextChoices):
        NONE = "", "Extra field"
        NAME = "name", "Full name"
        EMAIL = "email", "Email"
        PHONE = "phone", "Phone"
        COMPANY = "company", "Company"
        DESIGNATION = "designation", "Job title"
        SERVICE = "interested_service", "Interested service"
        MESSAGE = "message", "Message"

    form = models.ForeignKey(LeadForm, on_delete=models.CASCADE, related_name="fields")
    key = models.CharField(max_length=50, validators=[key_validator])
    label = models.CharField(max_length=120)
    field_type = models.CharField(max_length=20, choices=FieldType.choices, default=FieldType.TEXT)
    maps_to = models.CharField(max_length=20, choices=MapsTo.choices, blank=True)
    required = models.BooleanField(default=False)
    placeholder = models.CharField(max_length=120, blank=True)
    help_text = models.CharField(max_length=200, blank=True)
    choices = models.TextField(blank=True, help_text="For dropdown and choice fields: one option per line.")
    width = models.CharField(max_length=5, choices=[("full", "Full width"), ("half", "Half width")], default="full")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["form", "key"], name="leads_field_key_unique_per_form")]

    def __str__(self):
        return self.label

    @property
    def choice_list(self):
        return [c.strip() for c in self.choices.splitlines() if c.strip()]

    def clean(self):
        if self.key in {"website", "ts", "source_path", "source_item", "consent"}:
            raise ValidationError({"key": "This key is reserved."})
        if self.field_type in {"select", "radio", "checkboxes"} and not self.choice_list:
            raise ValidationError({"choices": "Add at least one option."})


class Lead(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        QUALIFIED = "qualified", "Qualified"
        PROPOSAL = "proposal_sent", "Proposal Sent"
        CONVERTED = "converted", "Converted"
        LOST = "lost", "Lost"

    form = models.ForeignKey(LeadForm, null=True, blank=True, on_delete=models.SET_NULL, related_name="leads")
    name = models.CharField(max_length=150, blank=True)
    email = models.EmailField(db_index=True)
    phone = models.CharField(max_length=40, blank=True)
    company = models.CharField(max_length=150, blank=True)
    designation = models.CharField("Job title", max_length=150, blank=True)
    inquiry_type = models.CharField(max_length=20, choices=LeadForm.Purpose.choices, default=LeadForm.Purpose.GENERAL, db_index=True)
    interested_service = models.CharField(max_length=200, blank=True)
    message = models.TextField(blank=True, max_length=5000)
    extra = models.JSONField(default=dict, blank=True)
    source_path = models.CharField(max_length=500, blank=True)
    source_item = models.ForeignKey("cms.ContentItem", null=True, blank=True, on_delete=models.SET_NULL, related_name="leads")
    referrer = models.CharField(max_length=500, blank=True)
    utm_source = models.CharField(max_length=100, blank=True)
    utm_medium = models.CharField(max_length=100, blank=True)
    utm_campaign = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_leads")
    follow_up_at = models.DateField(null=True, blank=True)
    consent_given = models.BooleanField(default=False)
    consent_text = models.CharField(max_length=400, blank=True)
    ip_hash = models.CharField(max_length=32, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "-created_at"]), models.Index(fields=["assigned_to", "status"])]

    def __str__(self):
        return f"{self.name or self.email} ({self.get_inquiry_type_display()})"


class LeadNote(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    body = models.TextField(max_length=4000)
    is_system = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class LeadAssignment(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="assignments")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
