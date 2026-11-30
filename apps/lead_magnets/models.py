"""Gated resources. Files live in private storage and are only served through signed, expiring download links."""
import os
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.utils import timezone
from django.utils.functional import LazyObject

from apps.cms.models import slug_validator
from apps.core.models import AuthorTrackedModel, SEOFieldsMixin, Status

PRIVATE_EXTENSIONS = {"pdf", "docx", "xlsx", "pptx", "zip", "csv", "txt"}


class PrivateStorage(LazyObject):
    def _setup(self):
        self._wrapped = FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


private_storage = PrivateStorage()


def magnet_path(instance, filename):
    base, ext = os.path.splitext(filename)
    return f"lead_magnets/{uuid.uuid4().hex}{ext.lower()}"


def validate_private_file(f):
    ext = os.path.splitext(f.name)[1].lstrip(".").lower()
    if ext not in PRIVATE_EXTENSIONS:
        raise ValidationError(f"Allowed file types: {', '.join(sorted(PRIVATE_EXTENSIONS))}.")
    if f.size > settings.MEDIA_MAX_UPLOAD_MB * 1024 * 1024 * 2:
        raise ValidationError(f"Files must be {settings.MEDIA_MAX_UPLOAD_MB * 2} MB or smaller.")


class LeadMagnet(AuthorTrackedModel, SEOFieldsMixin):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=120, unique=True, validators=[slug_validator])
    status = models.CharField(max_length=12, choices=[(Status.DRAFT, "Draft"), (Status.PUBLISHED, "Published"), (Status.ARCHIVED, "Archived")],
                              default=Status.DRAFT, db_index=True)
    summary = models.TextField(max_length=600, help_text="One or two sentences on the outcome the visitor gets.")
    description = models.TextField(blank=True, help_text="Landing page content.")
    benefits = models.TextField(blank=True, help_text="What's inside: one point per line.")
    cover_image = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    file = models.FileField(storage=private_storage, upload_to=magnet_path, blank=True, validators=[validate_private_file],
                            help_text="Optional for offers without a download (for example a free audit).")
    file_name = models.CharField(max_length=200, blank=True, help_text="Name the visitor's download is saved as.")
    form = models.ForeignKey("leads.LeadForm", on_delete=models.PROTECT, related_name="magnets",
                             help_text="Form the visitor completes before access.")
    button_label = models.CharField(max_length=60, default="Get instant access")
    success_title = models.CharField(max_length=150, default="Your resource is ready")
    success_message = models.TextField(default="Thank you. Use the button below to download it. We have also emailed you the link.", max_length=600)
    link_valid_hours = models.PositiveSmallIntegerField(default=72)
    max_downloads = models.PositiveSmallIntegerField(default=10, help_text="Per submission.")
    email_link = models.BooleanField(default=True, help_text="Email the download link to the visitor.")

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return f"/resources-download/{self.slug}/"

    @property
    def benefit_list(self):
        return [b.strip() for b in self.benefits.splitlines() if b.strip()]

    def save(self, *args, **kwargs):
        from apps.core.sanitize import sanitize_html

        self.description = sanitize_html(self.description)
        super().save(*args, **kwargs)


def default_expiry():
    return timezone.now() + timedelta(hours=72)


class LeadMagnetSubmission(models.Model):
    magnet = models.ForeignKey(LeadMagnet, on_delete=models.CASCADE, related_name="submissions")
    lead = models.ForeignKey("leads.Lead", on_delete=models.CASCADE, related_name="magnet_submissions")
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    expires_at = models.DateTimeField(default=default_expiry)
    download_count = models.PositiveIntegerField(default=0)
    last_downloaded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_valid(self):
        return timezone.now() < self.expires_at and self.download_count < self.magnet.max_downloads

    def get_download_url(self):
        return f"/resources-download/file/{self.token}/"
