from django.urls import path

from . import dashboard_views as v

app_name = "cms"

urlpatterns = [
    path("content-types/", v.ContentTypeList.as_view(), name="types"),
    path("content-types/new/", v.ContentTypeEditor.as_view(), name="type_create"),
    path("content-types/<int:pk>/", v.ContentTypeEditor.as_view(), name="type_edit"),
    path("content-types/<int:pk>/delete/", v.ContentTypeDelete.as_view(), name="type_delete"),
    path("content/review/", v.ReviewQueue.as_view(), name="review"),
    path("content/<slug:type_slug>/", v.ItemList.as_view(), name="items"),
    path("content/<slug:type_slug>/new/", v.ItemEditor.as_view(), name="item_create"),
    path("content/<slug:type_slug>/<int:pk>/", v.ItemEditor.as_view(), name="item_edit"),
    path("content/<slug:type_slug>/<int:pk>/delete/", v.ItemDelete.as_view(), name="item_delete"),
    path("content/<slug:type_slug>/<int:pk>/preview/", v.ItemPreview.as_view(), name="item_preview"),
    path("content/<slug:type_slug>/<int:pk>/revisions/", v.ItemRevisions.as_view(), name="item_revisions"),
    path("content/<slug:type_slug>/<int:pk>/revisions/<int:rid>/restore/", v.ItemRestore.as_view(), name="item_restore"),
    path("comments/", v.CommentList.as_view(), name="comments"),
    path("comments/<int:pk>/", v.CommentAction.as_view(), name="comment_action"),
]
