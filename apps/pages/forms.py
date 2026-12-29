from django import forms
from django.core.exceptions import ValidationError
from django.utils.text import slugify

from apps.cms.permissions import can_publish
from apps.core.forms import StyledModelForm, media_field
from apps.core.models import SEOFieldsMixin, Status
from apps.core.widgets import RichTextWidget
from apps.templates_manager.models import PageTemplate

from .models import DynamicPage


class DynamicPageForm(StyledModelForm):
    featured_image = media_field()
    og_image = media_field(label="Social sharing image")

    class Meta:
        model = DynamicPage
        fields = ["title", "slug", "parent", "subtitle", "summary", "body", "featured_image", "template", "use_custom_sections",
                  "status", "published_at", "show_in_nav", "position", *SEOFieldsMixin.SEO_FIELDS]
        widgets = {"summary": forms.Textarea(attrs={"rows": 3}), "body": RichTextWidget(),
                   "published_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                   "meta_description": forms.Textarea(attrs={"rows": 2}), "og_description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["template"].queryset = PageTemplate.objects.filter(kind="page")
        self.fields["template"].help_text = "Sections come from this template unless 'custom sections' is on."
        parents = DynamicPage.objects.filter(is_homepage=False).order_by("full_path")
        if self.instance.pk:
            parents = parents.exclude(pk=self.instance.pk)
        self.fields["parent"].queryset = parents
        self.fields["slug"].required = False
        self.fields["published_at"].required = False
        self.fields["published_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"]
        statuses = [Status.DRAFT, Status.PENDING, Status.PUBLISHED, Status.ARCHIVED] if can_publish(user) else [Status.DRAFT, Status.PENDING]
        self.fields["status"].choices = [(s.value, s.label) for s in statuses]
        if self.instance.pk and self.instance.status not in statuses:
            self.fields["status"].disabled = True
        if self.instance.is_homepage:
            for name in ("slug", "parent", "template", "use_custom_sections"):
                self.fields.pop(name, None)
        elif self.instance.pk and self.instance.listing_for_types.exists():
            for name in ("slug", "parent", "template", "use_custom_sections", "show_in_nav"):
                self.fields.pop(name, None)
            self.fields["title"].help_text = "This page is published at /services/. Service records and category pages stay on their own URLs."

    @property
    def fieldsets(self):
        main = [n for n in ("title", "slug", "parent", "subtitle", "summary", "body", "featured_image") if n in self.fields]
        side = [n for n in ("status", "published_at", "template", "use_custom_sections", "show_in_nav", "position") if n in self.fields]
        return {"main": [("Page", main), ("SEO", list(SEOFieldsMixin.SEO_FIELDS))], "side": [("Publishing and layout", side)]}

    def clean_slug(self):
        if self.instance.is_homepage:
            return ""
        return self.cleaned_data.get("slug") or slugify(self.data.get("title", ""))[:120]

    def clean(self):
        cleaned = super().clean()
        if not self.instance.is_homepage and not cleaned.get("template") and not cleaned.get("use_custom_sections"):
            raise ValidationError("Choose a template or switch on custom sections.")
        return cleaned
