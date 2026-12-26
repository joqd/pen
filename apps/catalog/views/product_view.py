from django.db.models import Avg, Count, Exists, OuterRef, Prefetch, Q, Subquery
from django_filters import rest_framework as django_filters
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.core.api import ContentLanguageMixin

from ..filters import AliasingOrderingFilter
from ..localization import annotate_localized_text, filter_translated_content
from ..models import (
    Collection,
    CollectionTranslation,
    Product,
    ProductTranslation,
    Review,
    ReviewStatus,
)
from ..models.product_model import ProductImage, ProductVariant
from ..serializers import (
    ProductDetailSerializer,
    ProductListSerializer,
    ReviewPaginationSerializer,
    ReviewReadSerializer,
)


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class CharInFilter(django_filters.BaseInFilter, django_filters.CharFilter):
    pass


class ProductFilter(django_filters.FilterSet):
    collections = CharInFilter(field_name='collections__slug', lookup_expr='in', label='Collection slugs')
    category = django_filters.CharFilter(field_name='category__slug', label='Category slug')
    featured = django_filters.BooleanFilter(label='Featured products')
    in_stock = django_filters.BooleanFilter(
        method='filter_in_stock',
        label='Only products with at least one active variant in stock',
    )

    class Meta:
        model = Product
        fields = ['featured', 'collections', 'category', 'in_stock']

    def filter_in_stock(self, queryset, name, value):
        # Uses Exists() rather than queryset.filter(variants__stock__gt=0),
        # which would JOIN the variants table into the main query and
        # duplicate rows for products with multiple matching variants — that
        # fan-out would corrupt the avg_rating / review_count aggregates
        # annotated in get_queryset(). Exists() is a correlated subquery, so
        # it never adds rows to the outer query.
        in_stock_variant = ProductVariant.objects.filter(
            product=OuterRef('pk'),
            is_active=True,
            stock__gt=0,
        )
        if value:
            return queryset.filter(Exists(in_stock_variant))
        return queryset.exclude(Exists(in_stock_variant))


class ProductViewSet(ContentLanguageMixin, viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]

    queryset = Product.objects.filter(status='active')
    pagination_class = StandardPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, AliasingOrderingFilter]
    filterset_class = ProductFilter
    search_fields = ['localized_title', 'slug', 'localized_short_description']
    # Real queryset/annotation field names that are valid to order by.
    ordering_fields = ['created_at', 'published_at', 'localized_title', 'min_price']
    # Public API param name -> real field name. Lets clients use the friendly
    # `?ordering=price` / `?ordering=-price` instead of the internal
    # `min_price` annotation name. See AliasingOrderingFilter above.
    ordering_param_aliases = {'price': 'min_price', 'title': 'localized_title'}
    # Always applied first, before whatever the client asked for (or the
    # default below): products with no in-stock active variant
    # (has_stock=False) sort after products that do, in every ordering and
    # on every page — regardless of any filter (e.g. in_stock=false) also
    # applied. See AliasingOrderingFilter.
    ordering_priority_fields = ['-has_stock']
    ordering = ['-published_at', '-id']
    lookup_field = 'slug'
    tags = ['Products']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return ProductDetailSerializer
        return ProductListSerializer

    def get_queryset(self):
        # Price doesn't live on Product — each ProductVariant has its own
        # price. "Availability" doesn't either — it depends on whether a
        # product has any active variant at all. Both are computed with
        # correlated Subquery/Exists expressions bound to OuterRef('pk'),
        # rather than as extra .filter()/Min() joins in the same
        # .annotate() call as the review aggregates below. Joining the
        # variants table directly into this query would duplicate rows
        # (fan-out) for products with multiple variants and corrupt
        # avg_rating / review_count. Subquery/Exists are fully isolated and
        # don't have that problem.
        active_variants_qs = ProductVariant.objects.filter(product=OuterRef('pk'), is_active=True)
        min_price_subquery = active_variants_qs.order_by('base_price_usd').values('base_price_usd')[:1]
        # Same idea as active_variants_qs above: a correlated Exists() bound
        # to OuterRef('pk'), so it never joins/fans-out the outer query. This
        # checks actual purchasable stock (stock__gt=0), not just "has an
        # active variant" — a product can have active variants that are all
        # out of stock, and those should still be pushed to the end of the
        # list (see ordering_priority_fields below).
        in_stock_variants_qs = active_variants_qs.filter(stock__gt=0)
        language = self.get_content_language()
        collections = filter_translated_content(
            Collection.objects.all(),
            CollectionTranslation,
            'collection',
            language,
        ).prefetch_related('translations')

        queryset = (
            Product.objects.select_related('category')
            .prefetch_related(
                'translations',
                Prefetch('collections', queryset=collections),
                Prefetch(
                    'variants',
                    queryset=ProductVariant.objects.filter(is_active=True).select_related('size'),
                    to_attr='active_variants',
                ),
                Prefetch(
                    'images',
                    queryset=ProductImage.objects.filter(media_kind='gallery'),
                    to_attr='gallery_images',
                ),
            )
            .annotate(
                avg_rating=Avg(
                    'reviews__rating',
                    filter=Q(reviews__status=ReviewStatus.APPROVED),
                ),
                review_count=Count(
                    'reviews',
                    filter=Q(reviews__status=ReviewStatus.APPROVED),
                ),
                min_price=Subquery(min_price_subquery),
                has_variants=Exists(active_variants_qs),
                has_stock=Exists(in_stock_variants_qs),
            )
            .distinct()
        )
        if self.action == 'retrieve':
            queryset = queryset.prefetch_related(
                'category__translations',
                'category__parent',
                'category__parent__translations',
            )
        queryset = annotate_localized_text(
            queryset, ProductTranslation, 'product', 'title', 'localized_title', language
        )
        queryset = annotate_localized_text(
            queryset,
            ProductTranslation,
            'product',
            'short_description',
            'localized_short_description',
            language,
        )
        return filter_translated_content(queryset, ProductTranslation, 'product', language)

    @extend_schema(
        tags=['Products'],
        parameters=[
            OpenApiParameter(
                name='ordering',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    'Order results by one of the following fields (prefix with `-` '
                    'for descending order, e.g. `-price`):\n\n'
                    '- `created_at` — product creation date\n'
                    '- `published_at` — product publish date (default ordering)\n'
                    '- `title` — product title (alphabetical)\n'
                    "- `price` — lowest price among the product's **active** "
                    'variants. Price is not stored on the product itself but on '
                    'each variant, so this orders by `MIN(price)` across the '
                    "product's active variants.\n\n"
                    'Regardless of which field/direction you choose (and regardless '
                    'of any other filter applied, e.g. `in_stock`), products with '
                    '**no in-stock active variant** always sort after every product '
                    'that has one — consistently across pages, not just within a '
                    'single page. '
                    'A `-id` tie-breaker is also applied automatically so pagination '
                    'stays stable even when many products tie on the chosen field.\n\n'
                    'Example: `?ordering=-price` or `?ordering=created_at,-title`'
                ),
            ),
            OpenApiParameter(
                name='in_stock',
                type=bool,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    'Filter by stock availability. `true` returns only products with '
                    'at least one active variant whose stock is greater than 0. '
                    '`false` returns only products with no such variant.'
                ),
            ),
        ],
    )
    def list(self, request, *args, **kwargs):
        """Return a paginated list of active products (status='active').

        Searchable by title/slug/short description (`search`) and filterable
        by category, collection, featured status, and stock availability
        (`in_stock`). See the `ordering` parameter for sorting options and how
        out-of-stock products are always placed at the end.
        """
        return super().list(request, *args, **kwargs)

    @extend_schema(tags=['Products'])
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)

    @extend_schema(
        tags=['Products'],
        parameters=[
            OpenApiParameter(
                name='page',
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Page number.',
            ),
            OpenApiParameter(
                name='page_size',
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Number of reviews per page. Maximum: 100.',
            ),
        ],
        responses=ReviewPaginationSerializer,
    )
    @action(detail=True, methods=['get'], url_path='reviews', pagination_class=StandardPagination)
    def reviews(self, request, slug=None):
        product = self.get_object()

        qs = Review.objects.filter(product=product).select_related('user', 'product')

        user = request.user
        if user.is_authenticated and user.is_staff:
            pass
        elif user.is_authenticated:
            qs = qs.filter(Q(status=ReviewStatus.APPROVED) | Q(user=user))
        else:
            qs = qs.filter(status=ReviewStatus.APPROVED)

        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = ReviewReadSerializer(page, many=True, context=self.get_serializer_context())
            return self.get_paginated_response(serializer.data)

        serializer = ReviewReadSerializer(qs, many=True, context=self.get_serializer_context())
        return Response(serializer.data)
