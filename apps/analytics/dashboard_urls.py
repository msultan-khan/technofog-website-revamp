from django.urls import path

from .dashboard_views import AnalyticsView

app_name = "analytics"
urlpatterns = [path("analytics/", AnalyticsView.as_view(), name="overview")]
