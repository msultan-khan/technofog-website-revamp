from django.urls import path

from . import dashboard_views as v

app_name = "navigation"

urlpatterns = [
    path("navigation/", v.MenuList.as_view(), name="list"),
    path("navigation/new/", v.MenuCreate.as_view(), name="create"),
    path("navigation/<int:pk>/", v.MenuEditor.as_view(), name="edit"),
    path("navigation/<int:pk>/delete/", v.MenuDelete.as_view(), name="delete"),
]
