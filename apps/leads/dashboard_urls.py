from django.urls import path

from . import dashboard_views as v

app_name = "leads"

urlpatterns = [
    path("leads/", v.LeadList.as_view(), name="list"),
    path("leads/export.csv", v.LeadExport.as_view(), name="export"),
    path("leads/<int:pk>/", v.LeadDetail.as_view(), name="detail"),
    path("leads/<int:pk>/delete/", v.LeadDelete.as_view(), name="delete"),
    path("lead-forms/", v.LeadFormList.as_view(), name="forms"),
    path("lead-forms/new/", v.LeadFormEditor.as_view(), name="form_create"),
    path("lead-forms/<int:pk>/", v.LeadFormEditor.as_view(), name="form_edit"),
    path("lead-forms/<int:pk>/delete/", v.LeadFormDelete.as_view(), name="form_delete"),
]
