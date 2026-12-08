from django.urls import path

from . import views

app_name = "brandkit"

urlpatterns = [
    path("", views.branding_settings, name="settings"),
]
