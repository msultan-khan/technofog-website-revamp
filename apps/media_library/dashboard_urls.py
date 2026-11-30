from django.urls import path

from . import dashboard_views as v

app_name = "media_library"

urlpatterns = [
    path("media/", v.MediaList.as_view(), name="list"),
    path("media/upload/", v.MediaUpload.as_view(), name="upload"),
    path("media/api/", v.MediaApi.as_view(), name="api"),
    path("media/<int:pk>/", v.MediaEdit.as_view(), name="edit"),
    path("media/<int:pk>/delete/", v.MediaDelete.as_view(), name="delete"),
]
