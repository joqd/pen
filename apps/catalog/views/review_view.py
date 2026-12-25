from django.db.models import Q
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import permissions, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core.api import ContentLanguageMixin

from ..models import Review, ReviewStatus
from ..serializers import ReviewReadSerializer, ReviewWriteSerializer

REVIEW_LIST_PARAMETERS = [
    OpenApiParameter(
        name='product',
        type=str,
        location=OpenApiParameter.QUERY,
        required=False,
        description='Filter reviews by product slug.',
    ),
    OpenApiParameter(
        name='post',
        type=str,
        location=OpenApiParameter.QUERY,
        required=False,
        description='Filter reviews by blog post slug.',
    ),
    OpenApiParameter(
        name='user',
        type=int,
        location=OpenApiParameter.QUERY,
        required=False,
        description='Filter reviews by user ID. Returns all visible reviews written by that user.',
    ),
]


@extend_schema(tags=['Reviews'])
@extend_schema_view(
    list=extend_schema(
        summary='List reviews',
        description=(
            'Returns a paginated list of reviews across products and blog posts. '
            'Anonymous users only see approved reviews. Authenticated users see approved '
            'reviews plus their own reviews in any status. Staff see all reviews.\n\n'
            'Use `product`, `post`, and `user` query parameters to filter the results.'
        ),
        parameters=REVIEW_LIST_PARAMETERS,
        responses={
            200: ReviewReadSerializer(many=True),
            400: OpenApiResponse(description='Invalid `user` filter value.'),
        },
    ),
    create=extend_schema(
        summary='Create review',
        description=(
            'Creates a product review or a blog post review. Provide exactly one of '
            '`product` or `post`. Post reviews are only accepted for published posts '
            'with comments enabled. A user may have one review per product or per post. '
            'New and updated reviews are set to `pending` status.'
        ),
        request=ReviewWriteSerializer,
        responses={
            201: ReviewReadSerializer,
            400: OpenApiResponse(
                description=(
                    'Invalid target, both or neither target provided, post is not published, '
                    'comments are disabled, duplicate review, or invalid rating/comment.'
                )
            ),
            403: OpenApiResponse(description='Authentication required.'),
        },
        examples=[
            OpenApiExample(
                name='Product review',
                summary='Review a product',
                value={
                    'product': 'linen-shirt',
                    'rating': 5,
                    'comment': 'Great quality.',
                },
                request_only=True,
            ),
            OpenApiExample(
                name='Post review',
                summary='Review a blog post',
                value={
                    'post': 'summer-collection',
                    'rating': 4,
                    'comment': 'Very useful article.',
                },
                request_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary='Retrieve review',
        responses={
            200: ReviewReadSerializer,
            404: OpenApiResponse(description='Review not found.'),
        },
    ),
    update=extend_schema(
        summary='Update review',
        description=(
            'Updates a review written by the authenticated user or any review for staff. '
            'Keep exactly one of `product` or `post` on the review; updating sets status '
            'back to `pending`.'
        ),
        request=ReviewWriteSerializer,
        responses={
            200: ReviewReadSerializer,
            400: OpenApiResponse(description='Invalid or duplicate review target.'),
            403: OpenApiResponse(description='You do not have permission to edit this review.'),
            404: OpenApiResponse(description='Review not found.'),
        },
    ),
    partial_update=extend_schema(
        summary='Partially update review',
        description=(
            'Partially updates a review written by the authenticated user or any review for staff. '
            'Updating sets status back to `pending`.'
        ),
        request=ReviewWriteSerializer,
        responses={
            200: ReviewReadSerializer,
            400: OpenApiResponse(description='Invalid or duplicate review target.'),
            403: OpenApiResponse(description='You do not have permission to edit this review.'),
            404: OpenApiResponse(description='Review not found.'),
        },
    ),
    destroy=extend_schema(
        summary='Delete review',
        responses={
            204: OpenApiResponse(description='Review deleted successfully.'),
            403: OpenApiResponse(description='You do not have permission to delete this review.'),
            404: OpenApiResponse(description='Review not found.'),
        },
    ),
)
class ReviewViewSet(ContentLanguageMixin, viewsets.ModelViewSet):
    permission_classes = (permissions.IsAuthenticatedOrReadOnly,)

    def get_queryset(self):
        qs = Review.objects.select_related('user', 'product', 'post')

        if not self.request.user.is_staff:
            if self.request.user.is_authenticated:
                qs = qs.filter(Q(status=ReviewStatus.APPROVED) | Q(user=self.request.user))
            else:
                qs = qs.filter(status=ReviewStatus.APPROVED)

        product_slug = self.request.query_params.get('product')
        if product_slug:
            qs = qs.filter(product__slug=product_slug)

        post_slug = self.request.query_params.get('post')
        if post_slug:
            qs = qs.filter(post__slug=post_slug)

        user_id = self.request.query_params.get('user')
        if user_id:
            try:
                user_id = int(user_id)
            except (TypeError, ValueError):
                raise ValidationError({'user': 'Must be a valid user ID.'})
            qs = qs.filter(user_id=user_id)

        return qs

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return ReviewWriteSerializer
        return ReviewReadSerializer

    def perform_update(self, serializer):
        if serializer.instance.user != self.request.user and not self.request.user.is_staff:
            raise PermissionDenied('You do not have permission to edit this comment.')
        serializer.save()

    def perform_destroy(self, instance):
        if instance.user != self.request.user and not self.request.user.is_staff:
            raise PermissionDenied('You do not have permission to delete this comment.')
        instance.delete()
