from django import forms
from django.core.exceptions import ValidationError

from apps.core.forms import StyledForm, StyledModelForm

from .models import MediaAsset


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(d, initial) for d in data]
        return [single(data, initial)] if data else []


class UploadForm(StyledForm):
    files = MultipleFileField(label="Files", help_text="Images (JPG, PNG, GIF, WebP), videos (MP4, WebM) or documents (PDF, Word, Excel, PowerPoint, TXT, CSV).")


class MediaEditForm(StyledModelForm):
    filename = forms.CharField(label="File name", required=False, help_text="Renames the stored file. The extension is kept.")
    replace_with = forms.FileField(label="Replace file", required=False, help_text="Upload a new file of the same kind. Pages that use this item update automatically.")

    class Meta:
        model = MediaAsset
        fields = ["title", "alt_text", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        import os

        if self.instance.file:
            self.fields["filename"].initial = os.path.splitext(os.path.basename(self.instance.file.name))[0]
        if not self.instance.is_image:
            self.fields["alt_text"].widget = forms.HiddenInput()

    def clean_replace_with(self):
        f = self.cleaned_data.get("replace_with")
        if f:
            from .models import kind_for_extension, validate_upload

            ext = validate_upload(f)
            if kind_for_extension(ext) != self.instance.kind:
                raise ValidationError("The replacement must be the same kind of file (image, video or document).")
        return f
