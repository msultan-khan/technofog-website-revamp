"""Database-driven menus. Items link to pages, content types, categories, records or URLs, and can nest."""
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import bootstrap_icon


class NavigationMenu(models.Model):
    class Location(models.TextChoices):
        HEADER = "header", "Main header menu"
        FOOTER = "footer", "Footer menu"
        FOOTER_SECONDARY = "footer_secondary", "Footer secondary (legal links)"
        UTILITY = "utility", "Top utility bar"
        SIDEBAR = "sidebar", "Sidebar navigation"

    name = models.CharField(max_length=80)
    location = models.CharField(max_length=20, choices=Location.choices, unique=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["location"]

    def __str__(self):
        return self.name


class NavigationItem(models.Model):
    class LinkType(models.TextChoices):
        PAGE = "page", "Page"
        CONTENT_TYPE = "content_type", "Content type listing"
        CATEGORY = "category", "Category"
        ITEM = "item", "Content record"
        URL = "url", "Custom URL"
        HEADING = "heading", "Heading only (dropdown parent)"

    menu = models.ForeignKey(NavigationMenu, on_delete=models.CASCADE, related_name="items")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    label = models.CharField(max_length=80, blank=True, help_text="Leave empty to use the linked record's name.")
    description = models.CharField(max_length=220, blank=True, help_text="Short description shown under the label in a mega menu dropdown.")
    mega_feature_title = models.CharField(max_length=90, blank=True, help_text="Optional promo card title on the right side of a mega menu (e.g. '*New* AEO Services').")
    mega_feature_text = models.CharField(max_length=260, blank=True, help_text="Optional promo card description.")
    mega_feature_button_label = models.CharField(max_length=60, blank=True, help_text="Optional promo card button text.")
    mega_feature_button_url = models.CharField(max_length=300, blank=True, help_text="Promo card link: /path/ or https:// URL.")
    link_type = models.CharField(max_length=20, choices=LinkType.choices, default=LinkType.PAGE)
    page = models.ForeignKey("pages.DynamicPage", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    content_type = models.ForeignKey("cms.ContentTypeDefinition", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    category = models.ForeignKey("categories.Category", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    item = models.ForeignKey("cms.ContentItem", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    url = models.CharField(max_length=300, blank=True, help_text="Internal path such as /contact/ or a full https:// URL.")
    auto_children = models.BooleanField("List categories automatically", default=False,
                                        help_text="For content type links: show categories marked 'show in navigation' as a dropdown.")
    position = models.IntegerField(default=0)
    is_visible = models.BooleanField(default=True)
    open_in_new_tab = models.BooleanField(default=False)
    icon = models.CharField(max_length=60, blank=True, validators=[bootstrap_icon])
    is_button = models.BooleanField("Show as CTA button", default=False)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.display_label

    def clean(self):
        required = {"page": self.page_id, "content_type": self.content_type_id, "category": self.category_id, "item": self.item_id}
        if self.link_type in required and not required[self.link_type]:
            raise ValidationError(f"Choose a {self.get_link_type_display().lower()} for this menu item.")
        if self.link_type == "url":
            if not self.url or not self.url.startswith(("/", "https://", "http://", "mailto:", "tel:", "#")):
                raise ValidationError({"url": "Enter a path starting with / or a full URL."})
        if self.link_type == "heading" and not self.label:
            raise ValidationError({"label": "A heading needs a label."})
        if self.parent_id:
            if self.parent_id == self.pk:
                raise ValidationError({"parent": "An item cannot be its own parent."})
            if self.parent.menu_id != self.menu_id:
                raise ValidationError({"parent": "The parent must be in the same menu."})

    @property
    def target(self):
        return {"page": self.page, "content_type": self.content_type, "category": self.category, "item": self.item}.get(self.link_type)

    @property
    def display_label(self):
        if self.label:
            return self.label
        t = self.target
        if t is None:
            return self.url or "Menu item"
        return getattr(t, "plural_name", None) or getattr(t, "name", None) or getattr(t, "title", str(t))

    @property
    def href(self):
        if self.link_type == "url":
            return self.url
        if self.link_type == "heading":
            return ""
        t = self.target
        return t.get_absolute_url() if t else ""

    @property
    def is_live(self):
        t = self.target
        if self.link_type == "page":
            return bool(t and t.status == "published")
        if self.link_type == "item":
            return bool(t and t.status == "published")
        if self.link_type == "category":
            return bool(t and t.is_active)
        if self.link_type == "content_type":
            return bool(t and t.is_public)
        return True
