from django import forms

from apps.cms.models import ContentTypeDefinition
from apps.core.forms import StyledModelForm

from .models import PageTemplate


class PageTemplateForm(StyledModelForm):
    class Meta:
        model = PageTemplate
        fields = ["name", "slug", "kind", "content_type", "description", "is_default"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["content_type"].queryset = ContentTypeDefinition.objects.all()
        if self.instance.pk:
            self.fields["kind"].disabled = True
            self.fields["kind"].help_text = "The kind is fixed after creation because sections depend on it."

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind") or self.instance.kind
        if kind in ("listing", "detail") and not cleaned.get("content_type"):
            self.add_error("content_type", "Listing and detail templates need a content type (its fields drive the bindings).")
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit)
        if obj.is_default:
            PageTemplate.objects.filter(kind=obj.kind, is_default=True, content_type=obj.content_type).exclude(pk=obj.pk).update(is_default=False)
        return obj
