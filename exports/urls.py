from django.urls import path

from .views import ExportCenterView


app_name = "exports"

urlpatterns = [
    path("", ExportCenterView.as_view(), name="overview"),
]