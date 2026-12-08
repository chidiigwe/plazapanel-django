from django.urls import path
from . import views

app_name = "serverfiles"

urlpatterns = [
    path("", views.server_file_browser, name="browser"),
    path("edit/", views.edit_file, name="edit"),
    path("create/", views.create_item, name="create"),
    path("upload/", views.upload_item, name="upload"),
    path("delete/", views.delete_item, name="delete"),
    path("download/", views.download_file, name="download"),
    path("backups/", views.server_file_backups, name="backups"),
    path("delete/", views.delete_file_confirm, name="delete"),
]
