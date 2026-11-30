from django.urls import path

from .dashboard_views import SEOSettingsView

app_name = "seo"
urlpatterns = [path("seo/", SEOSettingsView.as_view(), name="settings")]
