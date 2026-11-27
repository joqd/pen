from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views.post_create_view import BotPostCreateView
from .views.post_view import PostViewSet

router = DefaultRouter()
router.register(r'posts', PostViewSet, basename='post')

urlpatterns = [
    path('bot/posts/create/', BotPostCreateView.as_view(), name='bot_post_create'),
    path('', include(router.urls)),
]
