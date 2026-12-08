from django.urls import path
from .views import manage
app_name = 'djangoapps'
urlpatterns = [path('<int:pk>/', manage, name='manage')]
