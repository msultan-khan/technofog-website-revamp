from django.urls import path

from . import dashboard_views as v

app_name = "lead_magnets"

urlpatterns = [
    path("lead-magnets/", v.MagnetList.as_view(), name="list"),
    path("lead-magnets/new/", v.MagnetCreate.as_view(), name="create"),
    path("lead-magnets/<int:pk>/", v.MagnetUpdate.as_view(), name="edit"),
    path("lead-magnets/<int:pk>/delete/", v.MagnetDelete.as_view(), name="delete"),
    path("lead-magnets/<int:pk>/submissions/", v.SubmissionList.as_view(), name="submissions"),
]
