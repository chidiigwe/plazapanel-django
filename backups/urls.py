from django.urls import path
from . import views

app_name = 'backups'

urlpatterns = [
    path('', views.index, name='index'),
    path('create/', views.create, name='create'),
    path('<int:pk>/', views.detail, name='detail'),
    path('<int:pk>/edit/', views.edit, name='edit'),
    path('<int:pk>/run/', views.run, name='run'),
    path('<int:pk>/download/', views.download, name='download'),
    path('<int:pk>/restore/', views.restore, name='restore'),
    path('<int:pk>/delete/', views.delete, name='delete'),
]
