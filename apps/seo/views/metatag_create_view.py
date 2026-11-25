from drf_spectacular.utils import extend_schema
from rest_framework.generics import CreateAPIView

from apps.catalog.permissions import HasBotToken

from ..serializers.metatag_create_serializer import MetaTagCreateSerializer


@extend_schema(tags=['Bot'], request=MetaTagCreateSerializer, responses=MetaTagCreateSerializer)
class BotMetaTagCreateView(CreateAPIView):
    serializer_class = MetaTagCreateSerializer
    authentication_classes = []
    permission_classes = [HasBotToken]
