from drf_spectacular.utils import extend_schema
from rest_framework import filters, viewsets
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny

from apps.core.api import ContentLanguageMixin

from ..filters import AliasingOrderingFilter
from ..localization import annotate_localized_text
from ..models import Collection, CollectionTranslation
from ..serializers import (
    CollectionDetailSerializer,
    CollectionListSerializer,
)


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


@extend_schema(tags=['Collections'])
class CollectionViewSet(ContentLanguageMixin, viewsets.ReadOnlyModelViewSet):
    """ViewSet for reading Collection objects."""

    permission_classes = [AllowAny]

    queryset = Collection.objects.filter(is_active=True)
    pagination_class = StandardPagination
    filter_backends = [filters.SearchFilter, AliasingOrderingFilter]
    search_fields = ['localized_title', 'slug', 'localized_short_description']
    ordering_fields = ['localized_title', 'created_at']
    ordering_param_aliases = {'title': 'localized_title'}
    ordering = ['localized_title', 'id']
    lookup_field = 'slug'
    tags = ['Collections']

    def get_serializer_class(self):
        """Return list or detail serializer based on action."""
        if self.action == 'retrieve':
            return CollectionDetailSerializer
        return CollectionListSerializer

    def get_queryset(self):
        queryset = super().get_queryset().prefetch_related('translations')
        if self.action == 'retrieve':
            queryset = queryset.prefetch_related(
                'children__translations',
                'parent__translations',
            )
        language = self.get_content_language()
        queryset = annotate_localized_text(
            queryset, CollectionTranslation, 'collection', 'title', 'localized_title', language
        )
        return annotate_localized_text(
            queryset,
            CollectionTranslation,
            'collection',
            'short_description',
            'localized_short_description',
            language,
        )

    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)
