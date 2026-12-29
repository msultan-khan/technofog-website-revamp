import mimetypes
import os
import uuid
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import models
from django.utils import timezone
from django.utils.text import get_valid_filename, slugify

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}
VIDEO_EXTENSIONS = {"mp4", "webm"}
DOCUMENT_EXTENSIONS = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv"}
ALLOWED_EXTENSIONS = IMAGE_EXTENSIONS | DOCUMENT_EXTENSIONS | VIDEO_EXTENSIONS
THUMB_SIZE = (480, 480)


def kind_for_extension(ext):
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    return "document"


def upload_path(instance, filename):
    base, ext = os.path.splitext(filename)
    safe = slugify(base)[:60] or "file"
    return f"uploads/{timezone.now():%Y/%m}/{safe}-{uuid.uuid4().hex[:8]}{ext.lower()}"


def thumb_path(instance, filename):
    return f"thumbs/{timezone.now():%Y/%m}/{filename}"


def validate_upload(file):
    """Extension, size and (for images) real content checks. SVG is rejected because it can carry script."""
    name = getattr(file, "name", "") or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(f"Files of type .{ext or '?'} are not allowed. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.")
    limit_mb = getattr(settings, "VIDEO_MAX_UPLOAD_MB", settings.MEDIA_MAX_UPLOAD_MB) if ext in VIDEO_EXTENSIONS else settings.MEDIA_MAX_UPLOAD_MB
    if file.size > limit_mb * 1024 * 1024:
        raise ValidationError(f"Files must be {limit_mb} MB or smaller.")
    if ext in IMAGE_EXTENSIONS:
        from PIL import Image, UnidentifiedImageError

        try:
            pos = file.tell() if hasattr(file, "tell") else 0
            img = Image.open(file)
            img.verify()
            file.seek(pos)
        except (UnidentifiedImageError, OSError, SyntaxError):
            raise ValidationError("The file is not a valid image.")
        if img.width * img.height > 50_000_000:
            raise ValidationError("The image dimensions are too large.")
    return ext


class MediaAsset(models.Model):
    class Kind(models.TextChoices):
        IMAGE = "image", "Image"
        VIDEO = "video", "Video"
        DOCUMENT = "document", "Document"

    file = models.FileField(upload_to=upload_path, max_length=255)
    kind = models.CharField(max_length=10, choices=Kind.choices, db_index=True)
    title = models.CharField(max_length=200)
    alt_text = models.CharField(max_length=250, blank=True, help_text="Describes the image for screen readers and search engines.")
    description = models.TextField(blank=True, max_length=1000)
    original_name = models.CharField(max_length=255, blank=True)
    mime_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    thumbnail = models.ImageField(upload_to=thumb_path, blank=True, max_length=255)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["kind", "-created_at"])]

    def __str__(self):
        return self.title

    @property
    def url(self):
        return self.file.url if self.file else ""

    @property
    def thumb_url(self):
        if self.thumbnail:
            return self.thumbnail.url
        return self.url if self.kind == self.Kind.IMAGE else ""

    @property
    def extension(self):
        return os.path.splitext(self.file.name)[1].lstrip(".").lower() if self.file else ""

    @property
    def is_image(self):
        return self.kind == self.Kind.IMAGE

    @property
    def is_video(self):
        return self.kind == self.Kind.VIDEO

    def ingest(self, uploaded):
        """Validate an uploaded file and fill metadata. Call before save()."""
        ext = validate_upload(uploaded)
        self.kind = kind_for_extension(ext)
        self.original_name = get_valid_filename(os.path.basename(uploaded.name))[:255]
        self.mime_type = getattr(uploaded, "content_type", "") or mimetypes.guess_type(self.original_name)[0] or ""
        self.size = uploaded.size
        if not self.title:
            self.title = os.path.splitext(self.original_name)[0].replace("-", " ").replace("_", " ")[:200] or "Untitled"
        self.file = uploaded

    def build_thumbnail(self):
        if self.kind != self.Kind.IMAGE or not self.file:
            return
        from PIL import Image, ImageOps

        self.file.open("rb")
        with Image.open(self.file) as img:
            self.width, self.height = img.size
            if getattr(img, "is_animated", False):
                img.seek(0)
            img = ImageOps.exif_transpose(img)
            img.thumbnail(THUMB_SIZE)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
            buf = BytesIO()
            img.save(buf, format="WEBP", quality=82)
        self.file.close()
        if self.thumbnail:
            self.thumbnail.delete(save=False)
        name = os.path.splitext(os.path.basename(self.file.name))[0] + ".webp"
        self.thumbnail.save(name, ContentFile(buf.getvalue()), save=False)

    def replace_file(self, uploaded):
        """Swap the stored file while keeping the record (and every page that uses it)."""
        old_file, old_thumb = self.file.name, self.thumbnail.name if self.thumbnail else None
        old_kind = self.kind
        title = self.title
        self.ingest(uploaded)
        self.title = title
        if self.kind != old_kind:
            raise ValidationError("A replacement must be the same kind of file (image for image, document for document).")
        self.thumbnail = None
        self.save()
        self.build_thumbnail()
        self.save()
        storage = self.file.storage
        for name in (old_file, old_thumb):
            if name and name != self.file.name and storage.exists(name):
                storage.delete(name)

    def rename_file(self, new_base):
        """Rename the stored file (keeps extension). URLs change, so the CMS references by ID, not path."""
        storage = self.file.storage
        old = self.file.name
        ext = os.path.splitext(old)[1]
        directory = os.path.dirname(old)
        safe = slugify(new_base)[:80] or "file"
        target = storage.get_available_name(f"{directory}/{safe}{ext}")
        with storage.open(old, "rb") as fh:
            saved = storage.save(target, fh)
        self.file.name = saved
        self.save(update_fields=["file", "updated_at"])
        storage.delete(old)

    def delete(self, *args, **kwargs):
        storage = self.file.storage if self.file else None
        names = [self.file.name if self.file else None, self.thumbnail.name if self.thumbnail else None]
        result = super().delete(*args, **kwargs)
        for name in names:
            if storage and name and storage.exists(name):
                storage.delete(name)
        return result

    def usage(self):
        """Where this asset is referenced (best effort across known relations)."""
        found = []
        for rel in self._meta.get_fields(include_hidden=True):
            if rel.auto_created and not rel.concrete and (rel.one_to_many or rel.one_to_one):
                model = rel.related_model
                try:
                    qs = model._default_manager.filter(**{rel.field.name: self})
                except Exception:  # pragma: no cover
                    continue
                for obj in qs[:20]:
                    found.append((model._meta.verbose_name.title(), str(obj)))
        return found
