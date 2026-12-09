from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views.post_create_view import (
    BotPostCreateView,
    BotPostDetailView,
    BotPostMediaCreateView,
    BotPostMediaDeleteView,
)
from .views.post_view import PostViewSet

router = DefaultRouter()
router.register(r'posts', PostViewSet, basename='post')

urlpatterns = [
    path('bot/posts/create/', BotPostCreateView.as_view(), name='bot_post_create'),
    path('bot/posts/<str:slug>/', BotPostDetailView.as_view(), name='bot_post_detail'),
    path('bot/posts/<str:slug>/media/', BotPostMediaCreateView.as_view(), name='bot_post_media_create'),
    path('bot/posts/<str:slug>/media/<int:pk>/', BotPostMediaDeleteView.as_view(), name='bot_post_media_delete'),
    path('', include(router.urls)),
]
