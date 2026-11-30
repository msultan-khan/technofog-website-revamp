from django import forms
from django.core.exceptions import ValidationError
from django.utils.text import slugify

from apps.core.forms import StyledModelForm, media_field
from apps.core.models import SEOFieldsMixin
from apps.templates_manager.models import PageTemplate

from .models import Category, Tag


class CategoryForm(StyledModelForm):
    image = media_field(help_text="Card thumbnail on landing pages.")
    banner = media_field(help_text="Wide header image on the category page.")
    og_image = media_field(label="Social sharing image")

    class Meta:
        model = Category
        fields = ["name", "slug", "parent", "description", "icon", "image", "banner", "position", "show_in_nav", "is_active",
                  "listing_template", *SEOFieldsMixin.SEO_FIELDS]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "meta_description": forms.Textarea(attrs={"rows": 2}),
                   "og_description": forms.Textarea(attrs={"rows": 2})}

    FIELDSETS = [
        ("Category", ["name", "slug", "parent", "description", "icon", "image", "banner"]),
        ("Display", ["position", "show_in_nav", "is_active", "listing_template"]),
        ("SEO", SEOFieldsMixin.SEO_FIELDS),
    ]

    def __init__(self, *args, content_type, **kwargs):
        self.content_type = content_type
        super().__init__(*args, **kwargs)
        self.instance.content_type = content_type
        parents = Category.objects.filter(content_type=content_type).order_by("path")
        if self.instance.pk:
            parents = parents.exclude(pk__in=self.instance.descendant_ids())
        if not content_type.supports_subcategories:
            parents = parents.none()
            self.fields["parent"].help_text = "This content type does not use subcategories."
        self.fields["parent"].queryset = parents
        self.fields["parent"].label_from_instance = lambda c: ("— " * c.depth) + c.name
        self.fields["slug"].required = False
        self.fields["listing_template"].queryset = PageTemplate.objects.filter(kind__in=["listing", "category_landing"])

    def clean_slug(self):
        slug = self.cleaned_data.get("slug") or slugify(self.data.get("name", ""))[:120]
        if not slug:
            raise ValidationError("Enter a name or slug.")
        return slug

    def clean(self):
        cleaned = super().clean()
        slug, parent = cleaned.get("slug"), cleaned.get("parent")
        if slug:
            clash = Category.objects.filter(content_type=self.content_type, parent=parent, slug=slug).exclude(pk=self.instance.pk)
            if clash.exists():
                self.add_error("slug", "A sibling category already uses this slug.")
        return cleaned


class TagForm(StyledModelForm):
    class Meta:
        model = Tag
        fields = ["name", "slug"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False

    def clean_slug(self):
        return self.cleaned_data.get("slug") or slugify(self.data.get("name", ""))[:60]
