from django import forms

from apps.core.forms import StyledModelForm, media_field

from .models import SEOSettings


class SEOSettingsForm(StyledModelForm):
    default_og_image = media_field(label="Default social sharing image", help_text="1200 x 630 pixels works best.")

    class Meta:
        model = SEOSettings
        exclude = ["updated_at"]
        widgets = {"robots_txt": forms.Textarea(attrs={"rows": 10, "class": "form-control font-monospace"}),
                   "default_meta_description": forms.Textarea(attrs={"rows": 2})}

    FIELDSETS = [
        ("Defaults", ["title_suffix", "default_meta_description", "default_og_image", "allow_indexing"]),
        ("Structured data", ["organization_name", "organization_type"]),
        ("XML sitemap", ["sitemap_include_pages", "sitemap_include_content", "sitemap_include_categories", "sitemap_include_magnets"]),
        ("robots.txt", ["robots_txt"]),
    ]
