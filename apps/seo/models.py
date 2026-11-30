from django.db import models

from apps.core.models import SingletonModel

DEFAULT_ROBOTS = """User-agent: *
Disallow: /dashboard/
Disallow: /accounts/
Disallow: /django-admin/
Disallow: /resources-download/file/
Disallow: /search/
"""


class SEOSettings(SingletonModel):
    title_suffix = models.CharField(max_length=80, blank=True, help_text="Appended to page titles, for example ' | Company Name'. Empty uses ' | <site name>'.")
    default_meta_description = models.CharField(max_length=170, blank=True)
    default_og_image = models.ForeignKey("media_library.MediaAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    robots_txt = models.TextField(default=DEFAULT_ROBOTS, help_text="The sitemap line is added automatically.")
    allow_indexing = models.BooleanField(default=True, help_text="Turn off on staging sites: adds noindex to every page and blocks all crawlers.")
    organization_name = models.CharField(max_length=150, blank=True, help_text="Used in Organization structured data. Empty uses the site name.")
    organization_type = models.CharField(max_length=40, default="ProfessionalService",
                                         choices=[("Organization", "Organization"), ("ProfessionalService", "Professional service"),
                                                  ("Corporation", "Corporation"), ("LocalBusiness", "Local business")])
    sitemap_include_pages = models.BooleanField(default=True)
    sitemap_include_content = models.BooleanField(default=True)
    sitemap_include_categories = models.BooleanField(default=True)
    sitemap_include_magnets = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    CACHE_KEY = "seo-settings"

    class Meta:
        verbose_name = "SEO settings"
        verbose_name_plural = "SEO settings"

    def __str__(self):
        return "SEO settings"
