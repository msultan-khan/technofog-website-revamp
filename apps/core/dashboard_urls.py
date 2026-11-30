from django.urls import path

from .dashboard_views import WebsiteSettingsView

app_name = "core"
urlpatterns = [path("settings/", WebsiteSettingsView.as_view(), name="settings")]
