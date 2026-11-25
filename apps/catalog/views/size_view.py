from drf_spectacular.utils import extend_schema
from rest_framework.generics import ListCreateAPIView

from ..models import ProductSize
from ..permissions import HasBotToken
from ..serializers.size_serializer import ProductSizeSerializer


@extend_schema(tags=['Bot'])
class BotSizeListCreateView(ListCreateAPIView):
    serializer_class = ProductSizeSerializer
    authentication_classes = []
    permission_classes = [HasBotToken]
    pagination_class = None

    def get_queryset(self):
        qs = ProductSize.objects.prefetch_related('attributes')
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() in ('1', 'true'))
        return qs
