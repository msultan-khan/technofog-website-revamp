from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.cms import views_public as comment_views
from apps.content import views as content_views
from apps.core import views as core_views
from apps.lead_magnets import views as magnet_views
from apps.leads import views_public as lead_views
from apps.seo import views as seo_views

urlpatterns = [
    path("django-admin/", admin.site.urls),  # emergency superuser access only; the CMS lives at /dashboard/
    path("accounts/", include("apps.accounts.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    path("dashboard/", include("apps.accounts.manage_urls")),
    path("dashboard/", include("apps.cms.dashboard_urls")),
    path("dashboard/", include("apps.categories.dashboard_urls")),
    path("dashboard/", include("apps.templates_manager.dashboard_urls")),
    path("dashboard/", include("apps.pages.dashboard_urls")),
    path("dashboard/", include("apps.navigation.dashboard_urls")),
    path("dashboard/", include("apps.leads.dashboard_urls")),
    path("dashboard/", include("apps.lead_magnets.dashboard_urls")),
    path("dashboard/", include("apps.media_library.dashboard_urls")),
    path("dashboard/", include("apps.seo.dashboard_urls")),
    path("dashboard/", include("apps.analytics.dashboard_urls")),
    path("dashboard/", include("apps.core.dashboard_urls")),
    path("health/", core_views.health, name="health"),
    path("sitemap.xml", seo_views.sitemap, name="sitemap"),
    path("robots.txt", seo_views.robots, name="robots"),
    path("search/", content_views.search, name="search"),
    path("leads/submit/<slug:slug>/", lead_views.submit, name="lead_submit"),
    path("comments/<int:item_id>/", comment_views.post_comment, name="comment_post"),
    path("resources-download/file/<uuid:token>/", magnet_views.download, name="magnet_download"),
    path("resources-download/<slug:slug>/", magnet_views.landing, name="magnet_landing"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns += [
    path("", content_views.homepage, name="home"),
    path("<path:path>/", content_views.resolve, name="resolve"),
]

handler400 = "apps.core.views.bad_request"
handler403 = "apps.core.views.permission_denied"
handler404 = "apps.core.views.page_not_found"
handler500 = "apps.core.views.server_error"
