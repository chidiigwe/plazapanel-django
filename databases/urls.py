from django.urls import path

from . import views

app_name = 'databases'

urlpatterns = [
    path('', views.index, name='index'),
    path('create/', views.create, name='create'),
    path('<int:pk>/', views.detail, name='detail'),
    path('<int:pk>/edit/', views.edit, name='edit'),
    path('<int:pk>/provision/', views.provision, name='provision'),
    path('<int:pk>/deprovision/', views.deprovision, name='deprovision'),
    path('<int:pk>/reset-password/', views.reset_password, name='reset_password'),
    path('<int:pk>/test-connection/', views.connection_test, name='connection_test'),
    path('<int:pk>/credentials/download/', views.download_credentials, name='download_credentials'),
    path('<int:pk>/delete/', views.delete, name='delete'),
]
