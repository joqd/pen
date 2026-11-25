from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import CategoryViewSet, CollectionViewSet, ProductViewSet, ReviewViewSet
from .views.audio_view import (
    AudioListView,
    NextAudioView,
    PreviousAudioView,
    RandomAudioView,
)
from .views.product_create_view import BotProductCreateView
from .views.size_view import BotSizeListCreateView

router = DefaultRouter()
router.register(r'products', ProductViewSet, basename='product')
router.register(r'collections', CollectionViewSet, basename='collection')
router.register(r'categories', CategoryViewSet, basename='category')
router.register(r'reviews', ReviewViewSet, basename='review')


urlpatterns = [
    path('', include(router.urls)),
    path('bot/products/', BotProductCreateView.as_view(), name='bot-product-create'),
    path('bot/sizes/', BotSizeListCreateView.as_view(), name='bot-size-list-create'),
    path('audios/', AudioListView.as_view(), name='audio-list'),
    path('audios/random/', RandomAudioView.as_view(), name='audio-random'),
    path('audios/<int:pk>/next/', NextAudioView.as_view(), name='audio-next'),
    path('audios/<int:pk>/previous/', PreviousAudioView.as_view(), name='audio-previous'),
]
