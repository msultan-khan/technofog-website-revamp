"""Standalone pages rendered through templates. URLs resolve by full path (parent/child) with reserved paths protected."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.utils.text import slugify

from apps.cms.models import slug_validator
from apps.core.models import PublishableModel, SEOFieldsMixin
from apps.core.reserved import is_reserved_slug
from apps.core.sanitize import sanitize_html
from apps.templates_manager.models import BuilderConfigMixin


class DynamicPage(PublishableModel, SEOFieldsMixin, BuilderConfigMixin):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=120, blank=True, validators=[slug_validator], help_text="Leave empty only for the homepage.")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    full_path = models.CharField(max_length=500, unique=True, editable=False)
    subtitle = models.CharField(max_length=250, blank=True)
    summary = models.TextField("Short description", blank=True, max_length=600)
    body = models.TextField("Main content", blank=True)
    featured_image = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    template = models.ForeignKey("templates_manager.PageTemplate", null=True, blank=True, on_delete=models.SET_NULL, related_name="pages",
                                 limit_choices_to={"kind__in": ["page", "homepage"]})
    use_custom_sections = models.BooleanField(default=False, help_text="Design this page's sections individually instead of using the template's.")
    is_homepage = models.BooleanField(default=False)
    show_in_nav = models.BooleanField("Show in navigation", default=False, help_text="Adds the page to menus that list pages automatically.")
    position = models.IntegerField(default=0)

    class Meta:
        ordering = ["position", "title"]
        constraints = [models.UniqueConstraint(fields=["is_homepage"], condition=Q(is_homepage=True), name="pages_single_homepage")]

    def __str__(self):
        return self.title

    def compute_path(self):
        if self.is_homepage:
            return ""
        return f"{self.parent.full_path}/{self.slug}".strip("/") if self.parent_id else self.slug

    def clean(self):
        super().clean()
        if not self.is_homepage:
            if not self.slug:
                self.slug = slugify(self.title)[:120]
            if not self.slug:
                raise ValidationError({"slug": "A URL slug is required."})
        if self.parent_id:
            node, seen = self.parent, set()
            while node:
                if node.pk == self.pk or node.pk in seen:
                    raise ValidationError({"parent": "A page cannot be placed inside itself."})
                seen.add(node.pk)
                node = node.parent
        path = self.compute_path()
        if path and is_reserved_slug(path):
            raise ValidationError({"slug": "This URL is reserved for the system. Choose another slug."})
        if path and "/" not in path:
            from apps.cms.models import ContentTypeDefinition

            if ContentTypeDefinition.objects.filter(slug=path).exists():
                raise ValidationError({"slug": "A content type uses this URL. Choose another slug."})
        if DynamicPage.objects.filter(full_path=path).exclude(pk=self.pk).exists():
            raise ValidationError({"slug": "Another page already uses this URL."})

    @transaction.atomic
    def save(self, *args, **kwargs):
        self.body = sanitize_html(self.body)
        if not self.is_homepage and not self.slug:
            self.slug = slugify(self.title)[:120] or "page"
        old = DynamicPage.objects.filter(pk=self.pk).values_list("full_path", flat=True).first() if self.pk else None
        self.full_path = self.compute_path()
        super().save(*args, **kwargs)
        if old is not None and old != self.full_path:
            for child in self.children.all():
                child.save()

    def get_absolute_url(self):
        if self.is_homepage:
            return "/"
        if self.pk:
            ct = self.listing_for_types.first()
            if ct:
                return ct.get_absolute_url()
        return f"/{self.full_path}/"

    def active_config(self, draft=False):
        if self.use_custom_sections or self.is_homepage:
            return self.draft_config if draft else self.published_config
        if self.template:
            return self.template.draft_config if draft else self.template.published_config
        return {}

    def snapshot(self):
        return {"title": self.title, "slug": self.slug, "subtitle": self.subtitle, "summary": self.summary, "body": self.body,
                "status": self.status, "featured_image": self.featured_image_id, "template": self.template_id,
                "draft_config": self.draft_config, "use_custom_sections": self.use_custom_sections}

    def restore(self, snap):
        for f in ("title", "slug", "subtitle", "summary", "body", "use_custom_sections", "draft_config"):
            if f in snap:
                setattr(self, f, snap[f])
        self.featured_image_id = snap.get("featured_image")
        self.template_id = snap.get("template")


class PageRevision(models.Model):
    page = models.ForeignKey(DynamicPage, on_delete=models.CASCADE, related_name="revisions")
    snapshot = models.JSONField()
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
