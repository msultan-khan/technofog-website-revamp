"""Dynamic content: content type definitions, configurable fields, generic content items, revisions, comments.

No model classes are generated at runtime. Every content type shares ContentItem; type-specific values live in
ContentItem.data and are validated against ContentFieldDefinition rows (see docs/ARCHITECTURE.md, R4).
"""
import hashlib

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from apps.core.models import AuthorTrackedModel, PublishableModel, SEOFieldsMixin, Status, bootstrap_icon
from apps.core.reserved import validate_not_reserved
from apps.core.sanitize import plain_text, reading_time_minutes, sanitize_html

slug_validator = RegexValidator(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", "Use lowercase letters, numbers and hyphens only.")
key_validator = RegexValidator(r"^[a-z][a-z0-9_]{0,48}$", "Start with a letter; use lowercase letters, numbers and underscores.")


class ContentTypeDefinition(SEOFieldsMixin, models.Model):
    name = models.CharField(max_length=80, unique=True, help_text="Internal name, for example 'Whitepapers'.")
    singular_name = models.CharField(max_length=60)
    plural_name = models.CharField(max_length=60)
    slug = models.SlugField("URL slug", max_length=60, unique=True, validators=[slug_validator, validate_not_reserved],
                            help_text="Public URL prefix, for example 'whitepapers' gives /whitepapers/.")
    icon = models.CharField(max_length=60, default="file-earmark-text", validators=[bootstrap_icon], help_text="Bootstrap Icons name.")
    description = models.TextField(blank=True, max_length=1000, help_text="Shown on the public listing page.")
    supports_featured_image = models.BooleanField(default=True)
    supports_cover_image = models.BooleanField(default=False)
    supports_categories = models.BooleanField(default=True)
    supports_subcategories = models.BooleanField(default=True)
    supports_tags = models.BooleanField(default=True)
    supports_author = models.BooleanField(default=True)
    supports_publish_date = models.BooleanField(default=True)
    supports_seo = models.BooleanField(default=True)
    supports_comments = models.BooleanField(default=False)
    supports_body = models.BooleanField(default=True)
    supports_related = models.BooleanField(default=True)
    is_public = models.BooleanField(default=True, help_text="Publish a listing and detail pages on the website.")
    show_in_admin_nav = models.BooleanField(default=True, help_text="List this type in the dashboard sidebar.")
    is_system = models.BooleanField(default=False, editable=False)
    position = models.PositiveSmallIntegerField(default=100)
    items_per_page = models.PositiveSmallIntegerField(default=12)
    listing_template = models.ForeignKey("templates_manager.PageTemplate", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                         limit_choices_to={"kind": "listing"})
    detail_template = models.ForeignKey("templates_manager.PageTemplate", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                        limit_choices_to={"kind": "detail"})
    landing_template = models.ForeignKey("templates_manager.PageTemplate", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                         limit_choices_to={"kind": "category_landing"},
                                         help_text="Used for the type's main page when it has categories.")
    listing_page = models.ForeignKey("pages.DynamicPage", null=True, blank=True, on_delete=models.SET_NULL, related_name="listing_for_types",
                                     help_text="Optional custom-section page used for this type's main public URL.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "plural_name"]
        verbose_name = "content type"

    def __str__(self):
        return self.plural_name

    def clean(self):
        super().clean()
        if self.slug:
            from apps.pages.models import DynamicPage

            if DynamicPage.objects.filter(full_path=self.slug).exists():
                raise ValidationError({"slug": "A page already uses this URL. Choose another slug."})

    def get_absolute_url(self):
        return f"/{self.slug}/"

    def active_fields(self):
        return self.fields.filter(is_active=True).order_by("position", "id")


class ContentFieldDefinition(models.Model):
    class FieldType(models.TextChoices):
        TEXT = "text", "Short text"
        TEXTAREA = "textarea", "Long text"
        RICH_TEXT = "rich_text", "Rich text"
        NUMBER = "number", "Number"
        DATE = "date", "Date"
        URL = "url", "URL"
        EMAIL = "email", "Email"
        BOOLEAN = "boolean", "Yes / No"
        SELECT = "select", "Choice (one)"
        MULTI_SELECT = "multi_select", "Choice (many)"
        LIST = "list", "List (one item per line)"
        KEY_VALUE = "key_value", "Label and value pairs (Label | Value per line)"
        IMAGE = "image", "Image from media library"
        FILE = "file", "File from media library"

    content_type = models.ForeignKey(ContentTypeDefinition, on_delete=models.CASCADE, related_name="fields")
    key = models.CharField(max_length=50, validators=[key_validator], help_text="Machine name used in templates, for example 'client_name'.")
    label = models.CharField(max_length=80)
    field_type = models.CharField(max_length=20, choices=FieldType.choices, default=FieldType.TEXT)
    required = models.BooleanField(default=False)
    help_text = models.CharField(max_length=200, blank=True)
    choices = models.TextField(blank=True, help_text="For choice fields: one option per line.")
    position = models.PositiveSmallIntegerField(default=0)
    show_in_listing = models.BooleanField(default=False, help_text="Show the value on listing cards.")
    is_active = models.BooleanField(default=True, help_text="Inactive fields keep their saved data but are hidden.")

    RESERVED_KEYS = {"title", "subtitle", "slug", "summary", "body", "status", "author", "data", "id", "pk", "category", "categories", "tags"}

    class Meta:
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["content_type", "key"], name="cms_field_key_unique_per_type")]

    def __str__(self):
        return f"{self.content_type.singular_name}: {self.label}"

    def clean(self):
        if self.key in self.RESERVED_KEYS:
            raise ValidationError({"key": "This key is reserved for a built-in field."})
        if self.field_type in {"select", "multi_select"} and not self.choice_list:
            raise ValidationError({"choices": "Add at least one option."})

    @property
    def choice_list(self):
        return [c.strip() for c in self.choices.splitlines() if c.strip()]


class ContentItem(PublishableModel, SEOFieldsMixin):
    content_type = models.ForeignKey(ContentTypeDefinition, on_delete=models.PROTECT, related_name="items")
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=250, blank=True)
    slug = models.SlugField(max_length=200, validators=[slug_validator])
    summary = models.TextField("Short description", blank=True, max_length=600)
    body = models.TextField("Main content", blank=True)
    featured_image = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    cover_image = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="authored_items")
    assigned_editor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_items",
                                        help_text="An Editor can change items assigned to them.")
    categories = models.ManyToManyField("categories.Category", through="ContentCategory", blank=True, related_name="items")
    tags = models.ManyToManyField("categories.Tag", blank=True, related_name="items")
    related_items = models.ManyToManyField("self", blank=True, symmetrical=False, related_name="+")
    is_featured = models.BooleanField(default=False, db_index=True)
    allow_comments = models.BooleanField(default=True)
    data = models.JSONField(default=dict, blank=True)
    template_override = models.ForeignKey("templates_manager.PageTemplate", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                          limit_choices_to={"kind": "detail"}, help_text="Optional. Uses the content type's detail template when empty.")
    position = models.IntegerField(default=0, help_text="Manual ordering where a template sorts by position.")
    view_count = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        ordering = ["-published_at", "-created_at"]
        constraints = [models.UniqueConstraint(fields=["content_type", "slug"], name="cms_item_slug_unique_per_type")]
        indexes = [models.Index(fields=["content_type", "status", "-published_at"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.body = sanitize_html(self.body)
        if not self.slug:
            self.slug = slugify(self.title)[:200] or "item"
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.content_type_id and self.slug:
            from apps.categories.models import Category

            if Category.objects.filter(content_type_id=self.content_type_id, slug=self.slug, parent__isnull=True).exists():
                raise ValidationError({"slug": "A top-level category in this content type uses this slug. URLs would clash."})

    def get_absolute_url(self):
        return f"/{self.content_type.slug}/{self.slug}/"

    @property
    def reading_time(self):
        return reading_time_minutes(self.body)

    @property
    def excerpt(self):
        return self.summary or plain_text(self.body, 180)

    @property
    def primary_category(self):
        cats = list(self.categories.all())
        return cats[0] if cats else None

    def field_value(self, key, default=""):
        return (self.data or {}).get(key, default)

    def snapshot(self):
        return {
            "title": self.title, "subtitle": self.subtitle, "slug": self.slug, "summary": self.summary, "body": self.body,
            "status": self.status, "data": self.data, "featured_image": self.featured_image_id, "cover_image": self.cover_image_id,
            "seo": {f: getattr(self, f"{f}_id" if f == "og_image" else f) for f in self.SEO_FIELDS},
            "categories": list(self.categories.values_list("pk", flat=True)), "tags": list(self.tags.values_list("pk", flat=True)),
            "is_featured": self.is_featured,
        }

    def restore(self, snap):
        for f in ("title", "subtitle", "slug", "summary", "body", "data", "is_featured"):
            if f in snap:
                setattr(self, f, snap[f])
        self.featured_image_id = snap.get("featured_image")
        self.cover_image_id = snap.get("cover_image")
        for f, v in (snap.get("seo") or {}).items():
            setattr(self, f"{f}_id" if f == "og_image" else f, v if v is not None else ("" if f != "og_image" else None))


class ContentCategory(models.Model):
    item = models.ForeignKey(ContentItem, on_delete=models.CASCADE)
    category = models.ForeignKey("categories.Category", on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item", "category"], name="cms_item_category_unique")]


class ContentRevision(models.Model):
    item = models.ForeignKey(ContentItem, on_delete=models.CASCADE, related_name="revisions")
    snapshot = models.JSONField()
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.item} @ {self.created_at:%Y-%m-%d %H:%M}"


def hash_ip(ip):
    """Daily-salted hash: lets us rate-limit and spot abuse without storing IP addresses."""
    day = timezone.now().strftime("%Y%m%d")
    return hashlib.sha256(f"{settings.SECRET_KEY}:{day}:{ip}".encode()).hexdigest()[:32]


class Comment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        SPAM = "spam", "Spam"
        REJECTED = "rejected", "Rejected"

    item = models.ForeignKey(ContentItem, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="replies")
    name = models.CharField(max_length=80)
    email = models.EmailField(help_text="Never shown publicly.")
    body = models.TextField(max_length=3000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    is_staff_reply = models.BooleanField(default=False)
    ip_hash = models.CharField(max_length=32, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    moderated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    moderated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.name} on {self.item}"
