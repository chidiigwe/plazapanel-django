from django.urls import path
from . import views

app_name = "releasecheck"

urlpatterns = [
    path("", views.release_readiness, name="index"),
]
