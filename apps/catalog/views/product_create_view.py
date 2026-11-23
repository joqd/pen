from drf_spectacular.utils import extend_schema
from rest_framework.generics import CreateAPIView

from ..permissions import HasBotToken
from ..serializers.product_create_serializer import ProductCreateSerializer


@extend_schema(tags=['Bot'], request=ProductCreateSerializer, responses=ProductCreateSerializer)
class BotProductCreateView(CreateAPIView):
    serializer_class = ProductCreateSerializer
    authentication_classes = []
    permission_classes = [HasBotToken]
