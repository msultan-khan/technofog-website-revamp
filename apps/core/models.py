"""Shared abstract models, the site-wide settings singleton and the cross-cutting permission anchor."""
from django.conf import settings
from django.core.cache import cache
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

hex_color = RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Use a 6-digit hex colour such as #004AAD.")
bootstrap_icon = RegexValidator(r"^[a-z0-9-]{0,60}$", "Use a Bootstrap Icons name such as 'briefcase'.")


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuthorTrackedModel(TimeStampedModel):
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True


class Status(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING = "pending", "Pending review"
    PUBLISHED = "published", "Published"
    ARCHIVED = "archived", "Archived"


class PublishableModel(AuthorTrackedModel):
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    @property
    def is_live(self):
        return self.status == Status.PUBLISHED and (self.published_at is None or self.published_at <= timezone.now())

    def mark_published(self, user=None):
        self.status = Status.PUBLISHED
        if not self.published_at:
            self.published_at = timezone.now()
        if user:
            self.approved_by = user
            self.approved_at = timezone.now()


class SEOFieldsMixin(models.Model):
    """Per-record SEO data (the brief's SEOData), stored on each record so it is edited with it."""

    ROBOTS_CHOICES = [
        ("", "Default (index, follow)"),
        ("noindex, follow", "No index, follow links"),
        ("index, nofollow", "Index, do not follow links"),
        ("noindex, nofollow", "No index, no follow"),
    ]
    seo_title = models.CharField("SEO title", max_length=70, blank=True, help_text="Up to 60 characters is best. Defaults to the title.")
    meta_description = models.CharField(max_length=170, blank=True, help_text="Up to 160 characters. Defaults to the summary.")
    canonical_url = models.URLField(blank=True, help_text="Leave empty to use this page's own URL.")
    meta_robots = models.CharField(max_length=20, choices=ROBOTS_CHOICES, blank=True)
    og_title = models.CharField("Open Graph title", max_length=95, blank=True)
    og_description = models.CharField("Open Graph description", max_length=200, blank=True)
    og_image = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", verbose_name="Social sharing image")

    SEO_FIELDS = ["seo_title", "meta_description", "canonical_url", "meta_robots", "og_title", "og_description", "og_image"]

    class Meta:
        abstract = True


class SingletonModel(models.Model):
    CACHE_KEY = None

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(self.cache_key())

    def delete(self, *args, **kwargs):  # singletons are never deleted
        return None

    @classmethod
    def cache_key(cls):
        return cls.CACHE_KEY or f"singleton:{cls._meta.label_lower}"

    @classmethod
    def load(cls):
        obj = cache.get(cls.cache_key())
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(cls.cache_key(), obj, 300)
        return obj


class SiteSettings(SingletonModel):
    site_name = models.CharField(max_length=120, default="Business Website")
    tagline = models.CharField(max_length=200, blank=True)
    logo = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    logo_dark = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", help_text="Version for dark backgrounds (footer).")
    favicon = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    primary_color = models.CharField(max_length=7, default="#004AAD", validators=[hex_color])
    secondary_color = models.CharField(max_length=7, default="#3BB54A", validators=[hex_color])
    dark_color = models.CharField(max_length=7, default="#111827", validators=[hex_color])
    font_family = models.CharField(max_length=10, choices=[("inter", "Inter"), ("poppins", "Poppins")], default="inter")
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True, max_length=500)
    business_hours = models.CharField(max_length=200, blank=True)
    linkedin_url = models.URLField(blank=True)
    x_url = models.URLField("X (Twitter) URL", blank=True)
    facebook_url = models.URLField(blank=True)
    youtube_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    footer_about = models.TextField(blank=True, max_length=600)
    footer_logo = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", help_text="Logo shown at the top of the footer. Leave empty to use the dark-background logo.")
    copyright_text = models.CharField(max_length=200, blank=True, help_text="Leave empty for '© <year> <site name>. All rights reserved.'")
    header_cta_label = models.CharField(max_length=40, default="Book a Consultation", blank=True)
    header_cta_url = models.CharField(max_length=300, default="/consultation/", blank=True)
    header_style = models.CharField(
        max_length=14, default="solid", blank=True,
        choices=[("solid", "Solid background"), ("transparent", "Transparent over hero, solid on scroll")],
        help_text="Transparent mode overlays the header on a hero video or dark hero, then turns solid when the visitor scrolls.",
    )
    header_background_color = models.CharField(
        max_length=7, default="#FFFFFF", blank=True, validators=[hex_color],
        help_text="Header background in solid mode, and after scrolling in transparent mode.",
    )
    header_text_color = models.CharField(
        max_length=7, default="#111827", blank=True, validators=[hex_color],
        help_text="Brand and menu link colour on the solid header.",
    )
    header_transparent_text_color = models.CharField(
        max_length=7, default="#FFFFFF", blank=True, validators=[hex_color],
        help_text="Text colour while the transparent header sits over a hero video or dark hero.",
    )
    header_hover_color = models.CharField(
        max_length=7, default="#28A349", blank=True, validators=[hex_color],
        help_text="Colour of header links when hovered (default #28A349).",
    )
    header_show_search = models.BooleanField(default=True, help_text="Show the search icon in the header.")
    header_language_enabled = models.BooleanField(default=True, help_text="Show the language switcher in the header.")
    header_language_label = models.CharField(max_length=8, default="EN", blank=True, help_text="Current language code shown on the button, e.g. EN.")
    header_language_second_name = models.CharField(max_length=40, default="Svenska", blank=True, help_text="Name of the second language in the dropdown.")
    header_language_second_label = models.CharField(max_length=8, default="SV", blank=True, help_text="Short code of the second language, e.g. SV.")
    header_language_second_url = models.CharField(max_length=200, default="/sv/", blank=True, help_text="Link for the second language, e.g. /sv/.")
    comments_enabled = models.BooleanField(default=True, help_text="Master switch for visitor comments.")
    comments_require_approval = models.BooleanField(default=True, help_text="Hold new comments until a moderator approves them.")
    lead_notification_emails = models.TextField(blank=True, help_text="One email per line. Receives every new lead unless a form sets its own list.")
    first_party_analytics = models.BooleanField(default=True, help_text="Record anonymous page views and conversions (no cookies, no IP storage).")
    ga4_measurement_id = models.CharField(
        "Google Analytics 4 ID", max_length=20, blank=True,
        validators=[RegexValidator(r"^G-[A-Z0-9]{4,16}$", "Format: G-XXXXXXXXXX")],
        help_text="Optional. Adds the official GA4 tag. Only the ID is stored; no custom scripts can be injected.",
    )
    maintenance_mode = models.BooleanField(default=False, help_text="Show a maintenance page to visitors. Signed-in staff still see the site.")
    updated_at = models.DateTimeField(auto_now=True)

    CACHE_KEY = "site-settings"

    class Meta:
        verbose_name = "website settings"
        verbose_name_plural = "website settings"

    def __str__(self):
        return "Website settings"

    @property
    def notification_list(self):
        return [e.strip() for e in self.lead_notification_emails.splitlines() if e.strip()]


class SitePermission(models.Model):
    """Permissions not tied to one model. Unmanaged: no table, but Permission rows are created."""

    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            ("view_dashboard", "Can access the CMS dashboard"),
            ("manage_users", "Can manage users"),
            ("manage_roles", "Can manage roles and permissions"),
            ("manage_settings", "Can manage website settings"),
            ("manage_templates", "Can manage page templates"),
            ("manage_content_types", "Can manage content types"),
            ("manage_navigation", "Can manage navigation menus"),
            ("manage_media", "Can manage the media library"),
            ("manage_seo", "Can manage SEO settings"),
            ("publish_content", "Can publish content"),
            ("review_content", "Can review content submitted for approval"),
            ("manage_all_content", "Can edit content created by other users"),
            ("moderate_comments", "Can moderate comments"),
            ("manage_leads", "Can manage all leads"),
            ("manage_assigned_leads", "Can manage leads assigned to them"),
            ("manage_lead_forms", "Can manage lead forms and lead magnets"),
            ("view_analytics", "Can view analytics"),
        ]
