import datetime

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory
from django.utils.text import slugify

from apps.accounts.forms import BootstrapFormMixin
from apps.categories.models import Category, Tag
from apps.core.antispam import AntiSpamMixin
from apps.core.forms import StyledModelForm, media_field
from apps.core.models import SEOFieldsMixin, Status
from apps.core.sanitize import sanitize_html
from apps.core.widgets import RichTextWidget
from apps.media_library.models import MediaAsset
from apps.templates_manager.models import PageTemplate

from .models import ContentFieldDefinition, ContentItem, ContentTypeDefinition
from .permissions import allowed_statuses, can_manage_all

SEO_WIDGETS = {"meta_description": forms.Textarea(attrs={"rows": 2}), "og_description": forms.Textarea(attrs={"rows": 2})}


class ContentTypeForm(StyledModelForm):
    og_image = media_field(label="Social sharing image for the listing page")

    class Meta:
        model = ContentTypeDefinition
        fields = [
            "name", "singular_name", "plural_name", "slug", "icon", "description", "position", "items_per_page",
            "supports_featured_image", "supports_cover_image", "supports_body", "supports_categories", "supports_subcategories",
            "supports_tags", "supports_author", "supports_publish_date", "supports_seo", "supports_comments", "supports_related",
            "is_public", "show_in_admin_nav", "listing_template", "detail_template", "landing_template",
            *SEOFieldsMixin.SEO_FIELDS,
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), **SEO_WIDGETS}

    FIELDSETS = [
        ("Names and URL", ["name", "singular_name", "plural_name", "slug", "icon", "description"]),
        ("Features", ["supports_featured_image", "supports_cover_image", "supports_body", "supports_categories", "supports_subcategories",
                      "supports_tags", "supports_author", "supports_publish_date", "supports_seo", "supports_comments", "supports_related"]),
        ("Website display", ["is_public", "show_in_admin_nav", "position", "items_per_page", "listing_template", "detail_template", "landing_template"]),
        ("Listing page SEO", SEOFieldsMixin.SEO_FIELDS),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.is_system:
            self.fields["slug"].help_text += " Changing the URL of a system type breaks existing links; add redirects at your web server if you do."
        for name, kind in (("listing_template", "listing"), ("detail_template", "detail"), ("landing_template", "category_landing")):
            self.fields[name].queryset = PageTemplate.objects.filter(kind=kind)
            self.fields[name].help_text = self.fields[name].help_text or "Empty uses the default template for this kind."


class FieldDefinitionForm(StyledModelForm):
    class Meta:
        model = ContentFieldDefinition
        fields = ["label", "key", "field_type", "required", "show_in_listing", "is_active", "help_text", "choices", "position"]
        widgets = {"choices": forms.Textarea(attrs={"rows": 2}), "position": forms.NumberInput(attrs={"style": "max-width:90px"})}


FieldDefinitionFormSet = inlineformset_factory(
    ContentTypeDefinition, ContentFieldDefinition, form=FieldDefinitionForm, extra=1, can_delete=True,
)


# ---------------------------------------------------------------- dynamic custom fields

def build_custom_field(fd: ContentFieldDefinition):
    t = fd.field_type
    common = {"label": fd.label, "required": fd.required, "help_text": fd.help_text}
    if t == "text":
        return forms.CharField(max_length=300, **common)
    if t == "textarea":
        return forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=5000, **common)
    if t == "rich_text":
        return forms.CharField(widget=RichTextWidget(toolbar="basic"), **common)
    if t == "number":
        return forms.FloatField(**common)
    if t == "date":
        return forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), **common)
    if t == "url":
        return forms.URLField(assume_scheme="https", **common)
    if t == "email":
        return forms.EmailField(**common)
    if t == "boolean":
        return forms.BooleanField(required=False, label=fd.label, help_text=fd.help_text)
    if t == "select":
        return forms.ChoiceField(choices=[("", "Choose...")] + [(c, c) for c in fd.choice_list], **common)
    if t == "multi_select":
        return forms.MultipleChoiceField(choices=[(c, c) for c in fd.choice_list], widget=forms.CheckboxSelectMultiple, **common)
    if t == "list":
        return forms.CharField(widget=forms.Textarea(attrs={"rows": 4, "placeholder": "One item per line"}), **common)
    if t == "key_value":
        return forms.CharField(widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Label | Value"}), **common)
    if t in ("image", "file"):
        return media_field(kind="image" if t == "image" else "document", required=fd.required, label=fd.label, help_text=fd.help_text)
    return forms.CharField(**common)


def to_form_value(fd, value):
    if value in (None, ""):
        return None
    if fd.field_type == "list" and isinstance(value, list):
        return "\n".join(str(v) for v in value)
    if fd.field_type == "key_value" and isinstance(value, list):
        return "\n".join(f"{r.get('label', '')} | {r.get('value', '')}" for r in value if isinstance(r, dict))
    return value


def to_stored_value(fd, value):
    t = fd.field_type
    if value in (None, "", []):
        return [] if t in ("list", "key_value", "multi_select") else ("" if t != "boolean" else False)
    if t == "rich_text":
        return sanitize_html(value)
    if t == "date" and isinstance(value, datetime.date):
        return value.isoformat()
    if t == "list":
        return [line.strip() for line in value.splitlines() if line.strip()]
    if t == "key_value":
        rows = []
        for line in value.splitlines():
            if not line.strip():
                continue
            label, _, val = line.partition("|")
            rows.append({"label": label.strip(), "value": val.strip()})
        return rows
    if t in ("image", "file"):
        return value.pk if isinstance(value, MediaAsset) else value
    return value


class ContentItemForm(StyledModelForm):
    """Built per content type: core fields filtered by the type's feature flags plus its custom field definitions."""

    tags_text = forms.CharField(label="Tags", required=False, help_text="Comma-separated, for example: CRM, Automation")
    featured_image = media_field()
    cover_image = media_field()
    og_image = media_field(label="Social sharing image")

    class Meta:
        model = ContentItem
        fields = [
            "title", "subtitle", "slug", "summary", "body", "featured_image", "cover_image", "categories", "related_items",
            "author", "assigned_editor", "status", "published_at", "is_featured", "allow_comments", "position", "template_override",
            *SEOFieldsMixin.SEO_FIELDS,
        ]
        widgets = {
            "summary": forms.Textarea(attrs={"rows": 3}),
            "body": RichTextWidget(),
            "categories": forms.CheckboxSelectMultiple,
            "related_items": forms.SelectMultiple(attrs={"size": 8}),
            "published_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            **SEO_WIDGETS,
        }

    def __init__(self, *args, content_type, user, **kwargs):
        self.content_type = content_type
        self.user = user
        super().__init__(*args, **kwargs)
        self.instance.content_type = content_type
        ct = content_type
        self.fields["slug"].required = False
        self.fields["slug"].help_text = f"URL: /{ct.slug}/<slug>/. Leave empty to create it from the title."
        self.fields["published_at"].required = False
        self.fields["published_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]
        self.fields["published_at"].help_text = "Leave empty to use the moment it is published. A future date schedules it."

        drop = []
        if not ct.supports_body:
            drop.append("body")
        if not ct.supports_featured_image:
            drop.append("featured_image")
        if not ct.supports_cover_image:
            drop.append("cover_image")
        if not ct.supports_categories:
            drop.append("categories")
        if not ct.supports_tags:
            drop.append("tags_text")
        if not ct.supports_author:
            drop.append("author")
        if not ct.supports_publish_date:
            drop.append("published_at")
        if not ct.supports_comments:
            drop.append("allow_comments")
        if not ct.supports_related:
            drop.append("related_items")
        if not ct.supports_seo:
            drop.extend(SEOFieldsMixin.SEO_FIELDS)
        for name in drop:
            self.fields.pop(name, None)

        if "categories" in self.fields:
            cats = Category.objects.filter(content_type=ct, is_active=True).order_by("path")
            if not ct.supports_subcategories:
                cats = cats.filter(parent__isnull=True)
            self.fields["categories"].queryset = cats
            self.fields["categories"].label_from_instance = lambda c: ("— " * c.depth) + c.name
        if "related_items" in self.fields:
            qs = ContentItem.objects.exclude(pk=self.instance.pk).select_related("content_type").order_by("-updated_at")
            self.fields["related_items"].queryset = qs
            self.fields["related_items"].label_from_instance = lambda i: f"{i.content_type.singular_name}: {i.title}"
            self.fields["related_items"].help_text = "Hand-picked related records (also used for FAQs on detail pages)."
        User = get_user_model()
        staff = User.objects.filter(is_active=True, groups__isnull=False).distinct().order_by("first_name", "email")
        if "author" in self.fields:
            self.fields["author"].queryset = staff
            if not can_manage_all(user):
                self.fields["author"].disabled = True
            if not self.instance.pk:
                self.fields["author"].initial = user.pk
        self.fields["assigned_editor"].queryset = staff
        if not can_manage_all(user):
            self.fields["assigned_editor"].disabled = True
        self.fields["template_override"].queryset = PageTemplate.objects.filter(kind="detail")
        statuses = allowed_statuses(user, self.instance)
        self.fields["status"].choices = [(s.value, s.label) for s in statuses]
        if self.instance.pk and self.instance.status not in statuses:
            self.fields["status"].disabled = True
        if "tags_text" in self.fields and self.instance.pk:
            self.fields["tags_text"].initial = ", ".join(self.instance.tags.values_list("name", flat=True))

        self.custom_fields = list(ct.active_fields())
        for fd in self.custom_fields:
            name = f"cf_{fd.key}"
            self.fields[name] = build_custom_field(fd)
            if self.instance.pk:
                self.fields[name].initial = to_form_value(fd, (self.instance.data or {}).get(fd.key))
        self._apply_bootstrap()

    @property
    def fieldsets(self):
        core = [n for n in ("title", "subtitle", "slug", "summary", "body") if n in self.fields]
        media = [n for n in ("featured_image", "cover_image") if n in self.fields]
        custom = [f"cf_{fd.key}" for fd in self.custom_fields]
        seo = [n for n in SEOFieldsMixin.SEO_FIELDS if n in self.fields]
        side = [n for n in ("status", "published_at", "author", "assigned_editor", "is_featured", "allow_comments", "position", "template_override")
                if n in self.fields]
        org = [n for n in ("categories", "tags_text", "related_items") if n in self.fields]
        return {"main": [("Content", core), (f"{self.content_type.singular_name} details", custom), ("Images", media), ("SEO", seo)],
                "side": [("Publishing", side), ("Organisation", org)]}

    def clean_slug(self):
        slug = self.cleaned_data.get("slug") or slugify(self.cleaned_data.get("title") or self.data.get("title", ""))[:200]
        if not slug:
            raise ValidationError("Enter a slug or a title.")
        clash = ContentItem.objects.filter(content_type=self.content_type, slug=slug).exclude(pk=self.instance.pk)
        if clash.exists():
            raise ValidationError(f"Another {self.content_type.singular_name.lower()} already uses this slug.")
        return slug

    def clean_body(self):
        return sanitize_html(self.cleaned_data.get("body", ""))

    def clean(self):
        cleaned = super().clean()
        data = dict(self.instance.data or {})
        for fd in self.custom_fields:
            data[fd.key] = to_stored_value(fd, cleaned.get(f"cf_{fd.key}"))
        self.instance.data = data
        return cleaned

    def save_tags(self, item):
        if "tags_text" not in self.fields:
            return
        names = [t.strip() for t in self.cleaned_data.get("tags_text", "").split(",") if t.strip()]
        tags = []
        for name in names[:30]:
            slug = slugify(name)[:60]
            if not slug:
                continue
            tag = Tag.objects.filter(slug=slug).first() or Tag.objects.create(name=name[:60], slug=slug)
            tags.append(tag)
        item.tags.set(tags)


class PublicCommentForm(BootstrapFormMixin, AntiSpamMixin):
    name = forms.CharField(max_length=80, label="Name")
    email = forms.EmailField(label="Email", help_text="Never published.")
    body = forms.CharField(label="Comment", max_length=3000, widget=forms.Textarea(attrs={"rows": 4}))
    parent = forms.IntegerField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.init_antispam()
        self._apply_bootstrap()

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if body.lower().count("http") > 2:
            raise ValidationError("Comments may contain at most two links.")
        if len(body) < 3:
            raise ValidationError("Please write a little more.")
        return body


class StaffReplyForm(BootstrapFormMixin, forms.Form):
    body = forms.CharField(label="Reply", max_length=3000, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


STATUS_LABELS = dict(Status.choices)
