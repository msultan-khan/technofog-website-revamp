from django.urls import path

from . import dashboard_views as v

app_name = "pages"

urlpatterns = [
    path("pages/", v.PageList.as_view(), name="list"),
    path("pages/new/", v.PageEditor.as_view(), name="create"),
    path("pages/<int:pk>/", v.PageEditor.as_view(), name="edit"),
    path("pages/<int:pk>/delete/", v.PageDelete.as_view(), name="delete"),
    path("pages/<int:pk>/preview/", v.PagePreview.as_view(), name="preview"),
    path("pages/<int:pk>/sections/", v.PageBuilder.as_view(), name="builder"),
    path("pages/<int:pk>/sections/save/", v.PageBuilderSave.as_view(), name="builder_save"),
    path("pages/<int:pk>/sections/preview/", v.PageBuilderPreview.as_view(), name="builder_preview"),
    path("pages/<int:pk>/revisions/", v.PageRevisions.as_view(), name="revisions"),
    path("homepage/", v.HomepageBuilder.as_view(), name="homepage"),
    path("services-page/", v.ServicesPageBuilder.as_view(), name="services_page"),
]
