from django.urls import path

from . import dashboard_views as v

app_name = "templates_manager"

urlpatterns = [
    path("templates/", v.TemplateList.as_view(), name="list"),
    path("templates/new/", v.TemplateCreate.as_view(), name="create"),
    path("templates/<int:pk>/", v.TemplateBuilder.as_view(), name="builder"),
    path("templates/<int:pk>/settings/", v.TemplateSettings.as_view(), name="settings"),
    path("templates/<int:pk>/save/", v.TemplateSave.as_view(), name="save"),
    path("templates/<int:pk>/preview/", v.TemplatePreview.as_view(), name="preview"),
    path("templates/<int:pk>/versions/", v.TemplateRevisions.as_view(), name="revisions"),
    path("templates/<int:pk>/duplicate/", v.TemplateDuplicate.as_view(), name="duplicate"),
    path("templates/<int:pk>/delete/", v.TemplateDelete.as_view(), name="delete"),
]
