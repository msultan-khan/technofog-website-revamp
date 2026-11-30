"""First-party, privacy-respecting analytics: no cookies, no raw IPs, daily-rotating visitor hash."""
from django.db import models


class PageView(models.Model):
    path = models.CharField(max_length=500, db_index=True)
    kind = models.CharField(max_length=20, blank=True)
    content_item = models.ForeignKey("cms.ContentItem", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    page = models.ForeignKey("pages.DynamicPage", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    referrer_domain = models.CharField(max_length=200, blank=True)
    visitor_hash = models.CharField(max_length=32, blank=True, db_index=True)
    is_landing = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["created_at", "path"])]


class ConversionEvent(models.Model):
    class Kind(models.TextChoices):
        LEAD = "lead", "Form submission"
        MAGNET = "magnet", "Lead magnet sign-up"
        DOWNLOAD = "download", "Resource download"
        COMMENT = "comment", "Comment"

    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    path = models.CharField(max_length=500, blank=True)
    lead = models.ForeignKey("leads.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    magnet = models.ForeignKey("lead_magnets.LeadMagnet", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    form = models.ForeignKey("leads.LeadForm", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
