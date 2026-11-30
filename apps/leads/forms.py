from django import forms
from django.contrib.auth import get_user_model
from django.forms import inlineformset_factory

from apps.accounts.forms import BootstrapFormMixin
from apps.core.antispam import AntiSpamMixin
from apps.core.forms import StyledForm, StyledModelForm

from .models import Lead, LeadForm, LeadFormField

PHONE_RE = r"^[0-9+()\-.\s]{6,40}$"


def _service_choices():
    from apps.cms.models import ContentTypeDefinition
    from apps.cms.queries import published_items

    ct = ContentTypeDefinition.objects.filter(slug="services").first()
    names = list(published_items(ct).order_by("position", "title").values_list("title", flat=True)) if ct else []
    return [("", "Choose a service")] + [(n, n) for n in names] + [("Other", "Other / not sure")]


def _build_field(f: LeadFormField):
    common = {"label": f.label, "required": f.required, "help_text": f.help_text}
    attrs = {"placeholder": f.placeholder} if f.placeholder else {}
    t = f.field_type
    if t == "email":
        field = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={**attrs, "autocomplete": "email"}), **common)
    elif t == "phone":
        field = forms.RegexField(PHONE_RE, error_messages={"invalid": "Enter a valid phone number."},
                                 widget=forms.TextInput(attrs={**attrs, "autocomplete": "tel", "inputmode": "tel"}), **common)
    elif t == "textarea":
        field = forms.CharField(max_length=5000, widget=forms.Textarea(attrs={**attrs, "rows": 4}), **common)
    elif t == "select":
        field = forms.ChoiceField(choices=[("", f.placeholder or "Choose...")] + [(c, c) for c in f.choice_list], **common)
    elif t == "radio":
        field = forms.ChoiceField(choices=[(c, c) for c in f.choice_list], widget=forms.RadioSelect, **common)
    elif t == "checkboxes":
        field = forms.MultipleChoiceField(choices=[(c, c) for c in f.choice_list], widget=forms.CheckboxSelectMultiple, **common)
    elif t == "checkbox":
        field = forms.BooleanField(**common)
    elif t == "number":
        field = forms.IntegerField(min_value=0, max_value=10**12, widget=forms.NumberInput(attrs=attrs), **common)
    elif t == "date":
        field = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), **common)
    elif t == "time":
        field = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}), **common)
    elif t == "url":
        field = forms.URLField(assume_scheme="https", widget=forms.URLInput(attrs=attrs), **common)
    elif t == "service":
        field = forms.ChoiceField(choices=_service_choices(), **common)
    else:
        autocomplete = {"name": "name", "company": "organization", "designation": "organization-title"}.get(f.maps_to, "on")
        field = forms.CharField(max_length=300, widget=forms.TextInput(attrs={**attrs, "autocomplete": autocomplete}), **common)
    field.width = f.width
    field.maps_to = f.maps_to
    return field


class PublicLeadForm(BootstrapFormMixin, AntiSpamMixin):
    source_path = forms.CharField(required=False, max_length=500, widget=forms.HiddenInput)
    source_item = forms.IntegerField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, lead_form: LeadForm, **kwargs):
        self.lead_form = lead_form
        super().__init__(*args, **kwargs)
        self.defined = list(lead_form.fields.all())
        for f in self.defined:
            self.fields[f.key] = _build_field(f)
        if lead_form.consent_required:
            self.fields["consent"] = forms.BooleanField(label=lead_form.consent_text, required=True,
                                                        error_messages={"required": "Please confirm to continue."})
        self.init_antispam()
        self._apply_bootstrap()

    @property
    def visible_defined(self):
        return [self[f.key] for f in self.defined]

    def clean(self):
        cleaned = super().clean()
        has_email = any(f.maps_to == "email" or f.field_type == "email" for f in self.defined)
        if not has_email:
            raise forms.ValidationError("This form is misconfigured (no email field). Please contact us directly.")
        return cleaned

    def to_lead(self, request=None):
        from apps.cms.models import ContentItem, hash_ip
        from apps.core.antispam import client_ip

        d = self.cleaned_data
        lead = Lead(form=self.lead_form, inquiry_type=self.lead_form.purpose)
        extra = {}
        for f in self.defined:
            value = d.get(f.key)
            if isinstance(value, (list, tuple)):
                value = ", ".join(value)
            elif value is not None and not isinstance(value, (str, int, float, bool)):
                value = str(value)
            target = f.maps_to or ("email" if f.field_type == "email" else "")
            if target and getattr(lead, target, "") in ("", None):
                setattr(lead, target, str(value or "")[:5000])
            else:
                extra[f.label] = value
        lead.extra = extra
        lead.consent_given = bool(d.get("consent"))
        lead.consent_text = self.lead_form.consent_text if lead.consent_given else ""
        lead.source_path = (d.get("source_path") or "")[:500]
        if d.get("source_item"):
            lead.source_item = ContentItem.objects.filter(pk=d["source_item"]).first()
        if request is not None:
            lead.ip_hash = hash_ip(client_ip(request))
            lead.user_agent = request.META.get("HTTP_USER_AGENT", "")[:255]
            lead.referrer = request.META.get("HTTP_REFERER", "")[:500]
            for key in ("utm_source", "utm_medium", "utm_campaign"):
                setattr(lead, key, (request.POST.get(key) or request.GET.get(key) or "")[:100])
        return lead


def build_public_form(lead_form, data=None, initial=None, source_path="", source_item=None):
    initial = dict(initial or {})
    initial.setdefault("source_path", source_path)
    if source_item:
        initial.setdefault("source_item", source_item)
    if "service" in initial:
        for f in lead_form.fields.all():
            if f.field_type == "service" or f.maps_to == "interested_service":
                initial[f.key] = initial["service"]
    return PublicLeadForm(data, lead_form=lead_form, initial=initial)


# ---------------------------------------------------------------- dashboard forms

class LeadFormForm(StyledModelForm):
    class Meta:
        model = LeadForm
        fields = ["name", "slug", "purpose", "title", "intro", "submit_label", "success_message", "redirect_url",
                  "consent_required", "consent_text", "notify_emails", "is_active"]
        widgets = {"intro": forms.Textarea(attrs={"rows": 2}), "success_message": forms.Textarea(attrs={"rows": 2}),
                   "notify_emails": forms.Textarea(attrs={"rows": 2})}

    def clean_redirect_url(self):
        url = self.cleaned_data["redirect_url"].strip()
        if url and not url.startswith("/"):
            raise forms.ValidationError("Use an internal path starting with /, for example /thank-you/.")
        return url

    def clean_notify_emails(self):
        value = self.cleaned_data["notify_emails"]
        v = forms.EmailField()
        for line in [x.strip() for x in value.splitlines() if x.strip()]:
            v.clean(line)
        return value


class LeadFormFieldForm(StyledModelForm):
    class Meta:
        model = LeadFormField
        fields = ["label", "key", "field_type", "maps_to", "required", "width", "placeholder", "help_text", "choices", "position"]
        widgets = {"choices": forms.Textarea(attrs={"rows": 2}), "position": forms.NumberInput(attrs={"style": "max-width:90px"})}


LeadFormFieldFormSet = inlineformset_factory(LeadForm, LeadFormField, form=LeadFormFieldForm, extra=1, can_delete=True)


class LeadUpdateForm(StyledModelForm):
    class Meta:
        model = Lead
        fields = ["status", "assigned_to", "follow_up_at"]
        widgets = {"follow_up_at": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, can_assign=True, **kwargs):
        super().__init__(*args, **kwargs)
        User = get_user_model()
        self.fields["assigned_to"].queryset = User.objects.filter(is_active=True).filter(
            groups__permissions__codename__in=["manage_leads", "manage_assigned_leads"]).distinct().order_by("first_name", "email")
        self.fields["assigned_to"].label_from_instance = lambda u: f"{u} ({u.email})"
        if not can_assign:
            self.fields["assigned_to"].disabled = True


class LeadNoteForm(StyledForm):
    body = forms.CharField(label="Add a note", max_length=4000, widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Call summary, next steps..."}))
