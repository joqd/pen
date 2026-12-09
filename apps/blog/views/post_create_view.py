from django.conf import settings
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.generics import CreateAPIView, DestroyAPIView, RetrieveUpdateAPIView

from apps.accounts.models.user_model import User

from ..models.post_model import Post, PostMedia
from ..permissions import HasBotToken
from ..serializers.post_create_serializer import PostCreateSerializer, PostMediaCreateSerializer


class BotMixin:
    authentication_classes = []
    permission_classes = [HasBotToken]


@extend_schema(tags=['Bot'], request=PostCreateSerializer, responses=PostCreateSerializer)
class BotPostCreateView(BotMixin, CreateAPIView):
    serializer_class = PostCreateSerializer

    def perform_create(self, serializer):
        author_id = getattr(settings, 'BOT_POST_AUTHOR_ID', None)
        author = User.objects.filter(pk=author_id).first() if author_id else None
        serializer.save(author=author)


@extend_schema(tags=['Bot'], request=PostCreateSerializer, responses=PostCreateSerializer)
class BotPostDetailView(BotMixin, RetrieveUpdateAPIView):
    """GET / PUT / PATCH a post by slug (drafts included). Sent `media` items are appended."""

    serializer_class = PostCreateSerializer
    queryset = Post.objects.select_related('category').prefetch_related('media', 'collections')
    lookup_field = 'slug'


@extend_schema(tags=['Bot'], request=PostMediaCreateSerializer, responses=PostMediaCreateSerializer)
class BotPostMediaCreateView(BotMixin, CreateAPIView):
    """Upload one image to an existing post; the response has the file URL."""

    serializer_class = PostMediaCreateSerializer

    def perform_create(self, serializer):
        post = get_object_or_404(Post.objects.all(), slug=self.kwargs['slug'])
        serializer.save(post=post)


@extend_schema(tags=['Bot'])
class BotPostMediaDeleteView(BotMixin, DestroyAPIView):
    serializer_class = PostMediaCreateSerializer

    def get_queryset(self):
        return PostMedia.objects.filter(post__slug=self.kwargs['slug'])
