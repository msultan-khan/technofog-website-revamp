from django import forms

from apps.accounts.forms import BootstrapFormMixin
from apps.media_library.models import MediaAsset

from .models import SiteSettings
from .widgets import MediaPickerWidget


def media_field(kind="image", required=False, label=None, help_text=""):
    qs = MediaAsset.objects.filter(kind=kind) if kind else MediaAsset.objects.all()
    return forms.ModelChoiceField(qs, required=required, label=label, help_text=help_text, widget=MediaPickerWidget(kind=kind or ""))


class StyledModelForm(BootstrapFormMixin, forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


class StyledForm(BootstrapFormMixin, forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


class SiteSettingsForm(StyledModelForm):
    logo = media_field()
    logo_dark = media_field(label="Logo for dark backgrounds")
    footer_logo = media_field(label="Footer logo", help_text="Shown at the top of the footer. Leave empty to use the dark-background logo.")
    favicon = media_field(help_text="Square PNG, at least 64 x 64 pixels.")

    class Meta:
        model = SiteSettings
        exclude = ["updated_at"]
        widgets = {
            "primary_color": forms.TextInput(attrs={"type": "color"}),
            "secondary_color": forms.TextInput(attrs={"type": "color"}),
            "dark_color": forms.TextInput(attrs={"type": "color"}),
            "header_background_color": forms.TextInput(attrs={"type": "color"}),
            "header_text_color": forms.TextInput(attrs={"type": "color"}),
            "header_transparent_text_color": forms.TextInput(attrs={"type": "color"}),
            "header_hover_color": forms.TextInput(attrs={"type": "color"}),
            "address": forms.Textarea(attrs={"rows": 3}),
            "footer_about": forms.Textarea(attrs={"rows": 3}),
            "lead_notification_emails": forms.Textarea(attrs={"rows": 3}),
        }

    FIELDSETS = [
        ("Brand", ["site_name", "tagline", "logo", "logo_dark", "favicon", "primary_color", "secondary_color", "dark_color", "font_family"]),
        ("Header", ["header_style", "header_background_color", "header_text_color", "header_transparent_text_color", "header_hover_color",
                    "header_cta_label", "header_cta_url", "header_show_search",
                    "header_language_enabled", "header_language_label", "header_language_second_name", "header_language_second_label", "header_language_second_url"]),
        ("Footer", ["footer_logo", "copyright_text"]),
        ("Contact details", ["contact_email", "contact_phone", "address", "business_hours"]),
        ("Social profiles", ["linkedin_url", "x_url", "facebook_url", "youtube_url", "instagram_url"]),
        ("Comments", ["comments_enabled", "comments_require_approval"]),
        ("Leads", ["lead_notification_emails"]),
        ("Analytics", ["first_party_analytics", "ga4_measurement_id"]),
        ("Availability", ["maintenance_mode"]),
    ]

    def clean_lead_notification_emails(self):
        value = self.cleaned_data["lead_notification_emails"]
        validator = forms.EmailField()
        for line in [line.strip() for line in value.splitlines() if line.strip()]:
            validator.clean(line)
        return value
