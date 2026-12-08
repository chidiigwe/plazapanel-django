from django.urls import path
from . import file_views, upload_sessions, views

app_name = 'websites'

urlpatterns = [
    path('<int:pk>/django-plan/', views.django_deployment_plan, name='django_plan'),

    path('', views.index, name='index'),
    path('create/', views.create, name='create'),
    path('<int:pk>/', views.detail, name='detail'),
    path('<int:pk>/edit/', views.edit, name='edit'),
    path('<int:pk>/dns/', views.dns_guidance, name='dns'),
    path('<int:pk>/provision/', views.provision, name='provision'),
    path('<int:pk>/regenerate-nginx/', views.regenerate_nginx, name='regenerate_nginx'),
    path('<int:pk>/files/', file_views.fm_browse, name='files'),
    path('<int:pk>/deploy/', views.deploy, name='deploy'),
    path('<int:pk>/wordpress/', views.wordpress_install, name='wordpress_install'),
    path('<int:pk>/laravel/', views.laravel_install, name='laravel_install'),
    path('<int:pk>/composer/', views.composer_install, name='composer_install'),
    path('<int:pk>/deploy/zip/', views.deploy_zip, name='deploy_zip'),
    path('<int:pk>/files/upload/', file_views.fm_upload, name='file_upload'),
    path('<int:pk>/files/upload-folder/', file_views.fm_upload_folder, name='file_upload_folder'),
    path('<int:pk>/files/upload-session/', upload_sessions.upload_session_create, name='file_upload_session_create'),
    path('<int:pk>/files/upload-session/<int:session_id>/state/', upload_sessions.upload_session_state, name='file_upload_session_state'),
    path('<int:pk>/files/upload-session/<int:session_id>/file/', upload_sessions.upload_session_file, name='file_upload_session_file'),
    path('<int:pk>/files/upload-session/<int:session_id>/complete/', upload_sessions.upload_session_complete, name='file_upload_session_complete'),
    path('<int:pk>/files/upload-session/<int:session_id>/abandon/', upload_sessions.upload_session_abandon, name='file_upload_session_abandon'),
    path('<int:pk>/files/mkdir/', file_views.fm_mkdir, name='file_mkdir'),
    path('<int:pk>/files/rename/', file_views.fm_rename, name='file_rename'),
    path('<int:pk>/files/copy/', file_views.fm_copy, name='file_copy'),
    path('<int:pk>/files/move/', file_views.fm_move, name='file_move'),
    path('<int:pk>/files/zip/', file_views.fm_zip, name='file_zip'),
    path('<int:pk>/files/extract/', file_views.fm_extract, name='file_extract'),
    path('<int:pk>/files/download/', file_views.fm_download, name='file_download'),
    path('<int:pk>/files/create/', file_views.fm_create, name='file_create'),
    path('<int:pk>/files/edit/', file_views.fm_edit, name='file_edit'),
    path('<int:pk>/files/delete/', file_views.fm_delete, name='file_delete'),
    path('<int:pk>/toggle-active/', views.toggle_active, name='toggle_active'),
    path('<int:pk>/suspend/', views.suspend, name='suspend'),
    path('<int:pk>/delete-server-files/', views.delete_server_files, name='delete_server_files'),
    path('<int:pk>/delete/', views.delete, name='delete'),
    path("<int:pk>/apply-php-version/", views.apply_php_version_view, name="apply_php_version"),
]
