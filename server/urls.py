from django.urls import path
from . import views

app_name = 'server'

urlpatterns = [
    path('', views.overview, name='overview'),
    path('readiness/', views.readiness, name='readiness'),
    path('php-versions/', views.php_versions, name='php_versions'),
    path('service-status/', views.service_status, name='service_status'),
]
