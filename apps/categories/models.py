"""Hierarchical categories (adjacency list + materialised path) and tags. See ARCHITECTURE.md R1 and R6."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils.text import slugify

from apps.cms.models import slug_validator
from apps.core.models import SEOFieldsMixin, bootstrap_icon

MAX_DEPTH = getattr(settings, "CATEGORY_MAX_DEPTH", 5)


class Category(SEOFieldsMixin, models.Model):
    content_type = models.ForeignKey("cms.ContentTypeDefinition", on_delete=models.CASCADE, related_name="categories")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, validators=[slug_validator])
    path = models.CharField(max_length=700, editable=False, db_index=True)
    depth = models.PositiveSmallIntegerField(default=0, editable=False)
    description = models.TextField(blank=True, max_length=1000)
    icon = models.CharField(max_length=60, blank=True, validators=[bootstrap_icon])
    image = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                              help_text="Card thumbnail.")
    banner = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    position = models.IntegerField(default=0)
    show_in_nav = models.BooleanField("Show in navigation", default=True)
    is_active = models.BooleanField(default=True)
    listing_template = models.ForeignKey("templates_manager.PageTemplate", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                         help_text="Optional. Overrides the content type's listing or landing template.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(fields=["content_type", "path"], name="categories_path_unique_per_type"),
            models.UniqueConstraint(fields=["content_type", "parent", "slug"], name="categories_slug_unique_per_parent"),
        ]

    def __str__(self):
        return " / ".join(a.name for a in self.ancestors(include_self=True))

    def ancestors(self, include_self=False):
        chain, node, seen = [], (self if include_self else self.parent), set()
        while node is not None and node.pk not in seen:
            seen.add(node.pk)
            chain.append(node)
            node = node.parent
        return list(reversed(chain))

    def descendant_ids(self, include_self=True):
        ids = [self.pk] if include_self else []
        qs = Category.objects.filter(content_type_id=self.content_type_id, path__startswith=f"{self.path}/")
        ids.extend(qs.values_list("pk", flat=True))
        return ids

    def clean(self):
        super().clean()
        if not self.slug and self.name:
            self.slug = slugify(self.name)[:120]
        if self.parent_id:
            if self.parent.content_type_id != self.content_type_id:
                raise ValidationError({"parent": "The parent must belong to the same content type."})
            if self.pk and (self.parent_id == self.pk or self.parent.path.startswith(f"{self.path}/")):
                raise ValidationError({"parent": "A category cannot be placed inside itself."})
            if self.parent.depth + 1 >= MAX_DEPTH:
                raise ValidationError({"parent": f"Categories can be nested at most {MAX_DEPTH} levels deep."})
        elif self.content_type_id and self.slug:
            from apps.cms.models import ContentItem

            if ContentItem.objects.filter(content_type_id=self.content_type_id, slug=self.slug).exists():
                raise ValidationError({"slug": "A content item of this type already uses this slug. URLs would clash."})

    def _compute_path(self):
        return f"{self.parent.path}/{self.slug}" if self.parent_id else self.slug

    @transaction.atomic
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:120] or "category"
        old_path = None
        if self.pk:
            old_path = Category.objects.filter(pk=self.pk).values_list("path", flat=True).first()
        self.path = self._compute_path()
        self.depth = self.path.count("/")
        super().save(*args, **kwargs)
        if old_path and old_path != self.path:
            for child in self.children.all():
                child.save()  # cascades path changes down the subtree

    def get_absolute_url(self):
        return f"/{self.content_type.slug}/{self.path}/"


class Tag(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:60] or "tag"
        super().save(*args, **kwargs)
