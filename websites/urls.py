from django.urls import path
from . import views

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
    path('<int:pk>/files/', views.files, name='files'),
    path('<int:pk>/deploy/', views.deploy, name='deploy'),
    path('<int:pk>/wordpress/', views.wordpress_install, name='wordpress_install'),
    path('<int:pk>/laravel/', views.laravel_install, name='laravel_install'),
    path('<int:pk>/composer/', views.composer_install, name='composer_install'),
    path('<int:pk>/deploy/zip/', views.deploy_zip, name='deploy_zip'),
    path('<int:pk>/files/upload/', views.file_upload, name='file_upload'),
    path('<int:pk>/files/create/', views.file_create, name='file_create'),
    path('<int:pk>/files/edit/', views.file_edit, name='file_edit'),
    path('<int:pk>/files/delete/', views.file_delete, name='file_delete'),
    path('<int:pk>/toggle-active/', views.toggle_active, name='toggle_active'),
    path('<int:pk>/suspend/', views.suspend, name='suspend'),
    path('<int:pk>/delete-server-files/', views.delete_server_files, name='delete_server_files'),
    path('<int:pk>/delete/', views.delete, name='delete'),
    path("<int:pk>/apply-php-version/", views.apply_php_version_view, name="apply_php_version"),
]
