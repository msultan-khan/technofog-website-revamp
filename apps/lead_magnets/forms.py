from django import forms

from apps.core.forms import StyledModelForm, media_field
from apps.core.models import SEOFieldsMixin
from apps.core.widgets import RichTextWidget
from apps.leads.models import LeadForm

from .models import LeadMagnet


class LeadMagnetForm(StyledModelForm):
    cover_image = media_field()
    og_image = media_field(label="Social sharing image")

    class Meta:
        model = LeadMagnet
        fields = ["title", "slug", "status", "summary", "description", "benefits", "cover_image", "file", "file_name", "form",
                  "button_label", "success_title", "success_message", "link_valid_hours", "max_downloads", "email_link",
                  *SEOFieldsMixin.SEO_FIELDS]
        widgets = {"summary": forms.Textarea(attrs={"rows": 2}), "description": RichTextWidget(toolbar="basic"),
                   "benefits": forms.Textarea(attrs={"rows": 4}), "success_message": forms.Textarea(attrs={"rows": 2}),
                   "meta_description": forms.Textarea(attrs={"rows": 2}), "og_description": forms.Textarea(attrs={"rows": 2})}

    FIELDSETS = [
        ("Offer", ["title", "slug", "status", "summary", "description", "benefits", "cover_image"]),
        ("Gated resource", ["file", "file_name", "form", "button_label", "link_valid_hours", "max_downloads", "email_link"]),
        ("After sign-up", ["success_title", "success_message"]),
        ("SEO", SEOFieldsMixin.SEO_FIELDS),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["form"].queryset = LeadForm.objects.filter(is_active=True)
        self.fields["slug"].help_text = "Landing page: /resources-download/<slug>/"
        self.fields["link_valid_hours"].help_text = "How long the download link works."
