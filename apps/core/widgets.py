from django import forms


class RichTextWidget(forms.Textarea):
    """Quill editor bound to a hidden textarea. Output is sanitised server-side on save."""

    template_name = "dashboard/widgets/richtext.html"

    def __init__(self, attrs=None, toolbar="full"):
        attrs = {"rows": 10, **(attrs or {})}
        self.toolbar = toolbar
        super().__init__(attrs)

    def get_context(self, name, value, attrs):
        ctx = super().get_context(name, value, attrs)
        ctx["widget"]["toolbar"] = self.toolbar
        return ctx


class MediaPickerWidget(forms.Select):
    """Hidden value plus thumbnail preview and a 'Choose' button that opens the media library modal."""

    template_name = "dashboard/widgets/media_picker.html"

    def __init__(self, kind="image", attrs=None):
        self.kind = kind
        super().__init__(attrs)

    def get_context(self, name, value, attrs):
        ctx = super().get_context(name, value, attrs)
        from apps.media_library.models import MediaAsset

        asset = None
        if value not in (None, ""):
            try:
                asset = MediaAsset.objects.filter(pk=int(str(value))).first()
            except (TypeError, ValueError):
                asset = None
        ctx["widget"]["asset"] = asset
        ctx["widget"]["kind"] = self.kind
        ctx["widget"]["value_str"] = str(asset.pk) if asset else ""
        return ctx
