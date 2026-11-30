"""Page templates: ordered, validated section configurations with draft / published states and revisions."""
from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class BuilderConfigMixin(models.Model):
    """Shared by PageTemplate and DynamicPage (custom sections): draft vs published section configuration."""

    draft_config = models.JSONField(default=dict, blank=True)
    published_config = models.JSONField(default=dict, blank=True)
    config_version = models.PositiveIntegerField(default=0)
    config_published_at = models.DateTimeField(null=True, blank=True)
    config_published_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    config_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    @property
    def has_unpublished_changes(self):
        return (self.draft_config or {}) != (self.published_config or {})

    def save_draft(self, config):
        self.draft_config = config
        self.config_updated_at = timezone.now()
        self.save(update_fields=["draft_config", "config_updated_at"])

    def publish_config(self, user, config=None):
        if config is not None:
            self.draft_config = config
        self.published_config = self.draft_config
        self.config_version += 1
        self.config_published_at = timezone.now()
        self.config_published_by = user
        self.config_updated_at = timezone.now()
        self.save(update_fields=["draft_config", "published_config", "config_version", "config_published_at",
                                 "config_published_by", "config_updated_at"])


class PageTemplate(BuilderConfigMixin):
    class Kind(models.TextChoices):
        HOMEPAGE = "homepage", "Homepage"
        PAGE = "page", "Standalone page"
        LISTING = "listing", "Content listing"
        DETAIL = "detail", "Content detail"
        CATEGORY_LANDING = "category_landing", "Category landing (subcategory cards)"

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, unique=True)
    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    content_type = models.ForeignKey("cms.ContentTypeDefinition", null=True, blank=True, on_delete=models.SET_NULL, related_name="templates",
                                     help_text="Listing and detail templates are designed for one content type.")
    description = models.CharField(max_length=255, blank=True)
    is_default = models.BooleanField(default=False, help_text="Fallback template for this kind when nothing is assigned.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["kind", "name"]

    def __str__(self):
        return self.name

    @transaction.atomic
    def publish(self, user, note=""):
        self.publish_config(user)
        TemplateRevision.objects.create(template=self, version=self.config_version, config=self.published_config,
                                        published_by=user, note=note[:200])

    def usage_count(self):
        from apps.categories.models import Category
        from apps.cms.models import ContentItem, ContentTypeDefinition
        from apps.pages.models import DynamicPage

        return (
            ContentTypeDefinition.objects.filter(models.Q(listing_template=self) | models.Q(detail_template=self) | models.Q(landing_template=self)).count()
            + Category.objects.filter(listing_template=self).count()
            + ContentItem.objects.filter(template_override=self).count()
            + DynamicPage.objects.filter(template=self).count()
        )


class TemplateRevision(models.Model):
    template = models.ForeignKey(PageTemplate, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField()
    config = models.JSONField()
    note = models.CharField(max_length=200, blank=True)
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    published_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["template", "version"], name="tm_revision_unique_version")]
