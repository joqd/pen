from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework.generics import CreateAPIView

from apps.accounts.models.user_model import User

from ..permissions import HasBotToken
from ..serializers.post_create_serializer import PostCreateSerializer


@extend_schema(tags=['Bot'], request=PostCreateSerializer, responses=PostCreateSerializer)
class BotPostCreateView(CreateAPIView):
    serializer_class = PostCreateSerializer
    authentication_classes = []
    permission_classes = [HasBotToken]

    def perform_create(self, serializer):
        author_id = getattr(settings, 'BOT_POST_AUTHOR_ID', None)
        author = User.objects.filter(pk=author_id).first() if author_id else None
        serializer.save(author=author)
