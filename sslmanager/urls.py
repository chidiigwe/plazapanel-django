from django.urls import path
from . import views
app_name = 'sslmanager'
urlpatterns = [
    path('', views.index, name='index'),
    path('create/', views.create, name='create'),
    path('<int:pk>/', views.detail, name='detail'),
    path('<int:pk>/edit/', views.edit, name='edit'),
    path('<int:pk>/delete/', views.delete, name='delete'),
    path('<int:pk>/issue/', views.issue, name='issue'),
    path('<int:pk>/renew/', views.renew, name='renew'),
    path('<int:pk>/force-https/', views.toggle_force_https, name='toggle_force_https'),
]
