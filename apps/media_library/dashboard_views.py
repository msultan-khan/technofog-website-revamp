from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from apps.dashboard.generic import DashDeleteView, audit
from apps.dashboard.mixins import DashboardPermissionMixin

from .forms import MediaEditForm, UploadForm
from .models import MediaAsset


def asset_json(a):
    return {"id": a.pk, "title": a.title, "url": a.url, "thumb": a.thumb_url, "kind": a.kind, "alt": a.alt_text, "ext": a.extension,
            "size": a.size, "width": a.width, "height": a.height}


def filtered_assets(request):
    qs = MediaAsset.objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(alt_text__icontains=q) | Q(original_name__icontains=q) | Q(description__icontains=q))
    kind = request.GET.get("kind") or request.GET.get("type")
    if kind in MediaAsset.Kind.values:
        qs = qs.filter(kind=kind)
    ext = request.GET.get("ext", "")
    if ext.isalnum():
        qs = qs.filter(file__iendswith=f".{ext}")
    return qs


def save_upload(uploaded, user):
    asset = MediaAsset(uploaded_by=user)
    asset.ingest(uploaded)
    asset.save()
    asset.build_thumbnail()
    asset.save()
    audit.info("media uploaded pk=%s by=%s", asset.pk, user.pk)
    return asset


class MediaList(DashboardPermissionMixin, View):
    required_permissions = ("media_library.view_mediaasset",)

    def get(self, request):
        page = Paginator(filtered_assets(request), 36).get_page(request.GET.get("page"))
        params = request.GET.copy()
        params.pop("page", None)
        return render(request, "dashboard/media/list.html", {
            "page_obj": page, "q": request.GET.get("q", ""), "kind": request.GET.get("kind", ""), "querystring": params.urlencode(),
            "upload_form": UploadForm(), "can_upload": request.user.has_perm("media_library.add_mediaasset"),
            "breadcrumbs": [("Dashboard", reverse("dashboard:home")), ("Media Library", None)],
        })


class MediaUpload(DashboardPermissionMixin, View):
    required_permissions = ("media_library.add_mediaasset",)
    http_method_names = ["post"]

    def post(self, request):
        files = request.FILES.getlist("files") or request.FILES.getlist("file")
        ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
        created, errors = [], []
        for f in files[:20]:
            try:
                with transaction.atomic():
                    created.append(save_upload(f, request.user))
            except ValidationError as exc:
                errors.append(f"{f.name}: {' '.join(exc.messages)}")
        if ajax:
            return JsonResponse({"ok": not errors or bool(created), "assets": [asset_json(a) for a in created], "errors": errors},
                                status=200 if created or not errors else 400)
        if created:
            messages.success(request, f"{len(created)} file(s) uploaded.")
        for e in errors:
            messages.error(request, e)
        if not files:
            messages.error(request, "Choose at least one file.")
        return redirect("media_library:list")


class MediaEdit(DashboardPermissionMixin, View):
    required_permissions = ("media_library.change_mediaasset",)
    template_name = "dashboard/media/edit.html"

    def render_page(self, request, asset, form):
        crumbs = [("Dashboard", reverse("dashboard:home")), ("Media Library", reverse("media_library:list")), (asset.title, None)]
        return render(request, self.template_name, {"asset": asset, "form": form, "usage": asset.usage(), "breadcrumbs": crumbs})

    def get(self, request, pk):
        asset = get_object_or_404(MediaAsset, pk=pk)
        return self.render_page(request, asset, MediaEditForm(instance=asset))

    def post(self, request, pk):
        asset = get_object_or_404(MediaAsset, pk=pk)
        form = MediaEditForm(request.POST, request.FILES, instance=asset)
        if not form.is_valid():
            return self.render_page(request, asset, form)
        asset = form.save()
        import os

        new_name = form.cleaned_data.get("filename", "").strip()
        current = os.path.splitext(os.path.basename(asset.file.name))[0]
        try:
            if form.cleaned_data.get("replace_with"):
                asset.replace_file(form.cleaned_data["replace_with"])
                messages.success(request, "File replaced. Every page that uses it now shows the new file.")
            elif new_name and new_name != current:
                asset.rename_file(new_name)
                messages.success(request, "File renamed.")
            else:
                messages.success(request, "Details saved.")
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        return redirect("media_library:edit", pk=asset.pk)


class MediaDelete(DashDeleteView):
    model = MediaAsset
    required_permissions = ("media_library.delete_mediaasset",)
    list_url_name = "media_library:list"


class MediaApi(DashboardPermissionMixin, View):
    """JSON listing for the media picker."""

    required_permissions = ("media_library.view_mediaasset",)

    def get(self, request):
        page = Paginator(filtered_assets(request), 24).get_page(request.GET.get("page"))
        return JsonResponse({"results": [asset_json(a) for a in page], "page": page.number, "pages": page.paginator.num_pages,
                             "can_upload": request.user.has_perm("media_library.add_mediaasset")})
