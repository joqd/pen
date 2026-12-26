from django.db.models import Prefetch
from drf_spectacular.utils import extend_schema
from rest_framework import filters, viewsets
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny

from apps.core.api import ContentLanguageMixin

from ..filters import AliasingOrderingFilter
from ..localization import annotate_localized_text, filter_translated_content
from ..models import (
    Category,
    CategoryTranslation,
    Product,
    ProductStatus,
    ProductTranslation,
)
from ..serializers import CategoryDetailSerializer, CategoryListSerializer


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class CategoryViewSet(ContentLanguageMixin, viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]

    queryset = Category.objects.filter(is_active=True)
    pagination_class = StandardPagination
    filter_backends = [filters.SearchFilter, AliasingOrderingFilter]
    search_fields = ['localized_title', 'slug', 'localized_short_description']
    ordering_fields = ['localized_title', 'created_at']
    ordering_param_aliases = {'title': 'localized_title'}
    ordering = ['localized_title', 'id']
    lookup_field = 'slug'
    tags = ['Categories']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return CategoryDetailSerializer
        return CategoryListSerializer

    def get_queryset(self):
        language = self.get_content_language()
        queryset = super().get_queryset()
        if self.action == 'retrieve':
            children = filter_translated_content(
                Category.objects.filter(is_active=True),
                CategoryTranslation,
                'category',
                language,
            ).prefetch_related('translations')
            products = filter_translated_content(
                Product.objects.filter(status=ProductStatus.ACTIVE),
                ProductTranslation,
                'product',
                language,
            ).prefetch_related(
                'translations',
                'collections__translations',
                'images',
                'variants__size',
            )
            queryset = queryset.prefetch_related(
                Prefetch('children', queryset=children),
                'parent__translations',
                Prefetch('products', queryset=products),
            ).select_related('parent')
        else:
            queryset = queryset.prefetch_related('translations')

        queryset = annotate_localized_text(
            queryset, CategoryTranslation, 'category', 'title', 'localized_title', language
        )
        queryset = annotate_localized_text(
            queryset,
            CategoryTranslation,
            'category',
            'short_description',
            'localized_short_description',
            language,
        )
        return filter_translated_content(queryset, CategoryTranslation, 'category', language)

    @extend_schema(tags=['Categories'])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(tags=['Categories'])
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)
