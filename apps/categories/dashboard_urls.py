from django.urls import path

from . import dashboard_views as v

app_name = "categories"

urlpatterns = [
    path("categories/", v.CategoryIndex.as_view(), name="index"),
    path("categories/<slug:type_slug>/", v.CategoryList.as_view(), name="list"),
    path("categories/<slug:type_slug>/new/", v.CategoryCreate.as_view(), name="create"),
    path("categories/<slug:type_slug>/<int:pk>/", v.CategoryUpdate.as_view(), name="edit"),
    path("categories/<slug:type_slug>/<int:pk>/delete/", v.CategoryDelete.as_view(), name="delete"),
    path("tags/", v.TagList.as_view(), name="tags"),
    path("tags/new/", v.TagCreate.as_view(), name="tag_create"),
    path("tags/<int:pk>/", v.TagUpdate.as_view(), name="tag_edit"),
    path("tags/<int:pk>/delete/", v.TagDelete.as_view(), name="tag_delete"),
]
