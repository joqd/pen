from rest_framework import serializers

from apps.accounts.models.user_model import User
from apps.catalog.serializers.localization import LocalizedContentSerializerMixin
from apps.catalog.serializers.product_serializer import ProductListSerializer
from apps.seo.serializers.metatag_serializer import MetaTagSerializer
from apps.seo.views.schema_builders_view import ArticleSchemaBuilder, BreadcrumbSchemaBuilder

from ..models.post_model import Post, PostMedia
from ..services.related_products import get_related_products_queryset


class PostMediaSerializer(serializers.ModelSerializer):
    is_video = serializers.BooleanField(read_only=True)

    class Meta:
        model = PostMedia
        fields = (
            'id',
            'file',
            'alt_text',
            'is_video',
        )


class AuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            'full_name',
            'avatar',
        )


class PostListSerializer(LocalizedContentSerializerMixin, serializers.ModelSerializer):
    category = serializers.SerializerMethodField()
    author = AuthorSerializer()
    featured_image = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = (
            'id',
            'title',
            'slug',
            'language',
            'excerpt',
            'featured',
            'featured_image',
            'category',
            'author',
            'published_at',
            'view_count',
        )

    def get_category(self, obj) -> str | None:
        if not obj.category_id:
            return None
        return self.localized(obj.category, 'title')

    def get_featured_image(self, obj) -> str | None:
        if not obj.featured_image:
            return None

        request = self.context.get('request')
        if request:
            return request.build_absolute_uri(obj.featured_image.url)

        return obj.featured_image.url


class PostDetailSerializer(serializers.ModelSerializer):
    category = serializers.SlugRelatedField(read_only=True, slug_field='slug')
    author = AuthorSerializer()
    featured_image = serializers.SerializerMethodField()
    media = PostMediaSerializer(many=True, read_only=True)
    meta_tag = MetaTagSerializer(read_only=True)
    json_ld = serializers.SerializerMethodField()
    breadcrumb_ld = serializers.SerializerMethodField()
    related_products = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = (
            'id',
            'title',
            'slug',
            'language',
            'excerpt',
            'content_html',
            'featured',
            'featured_image',
            'category',
            'author',
            'view_count',
            'allow_comments',
            'media',
            'meta_tag',
            'json_ld',
            'breadcrumb_ld',
            'related_products',
            'published_at',
            'updated_at',
        )

    def get_featured_image(self, obj) -> str | None:
        if not obj.featured_image:
            return None

        request = self.context.get('request')
        if request:
            return request.build_absolute_uri(obj.featured_image.url)

        return obj.featured_image.url

    def get_json_ld(self, obj) -> dict:
        return ArticleSchemaBuilder(
            obj,
            request=self.context.get('request'),
            language=obj.language,
        ).to_json_ld()

    def get_breadcrumb_ld(self, obj) -> dict:
        return BreadcrumbSchemaBuilder.for_post(
            obj,
            request=self.context.get('request'),
            language=obj.language,
        ).to_json_ld()

    def get_related_products(self, obj) -> list:
        collection_ids = [collection.id for collection in obj.collections.all()]
        products = get_related_products_queryset(collection_ids)
        return ProductListSerializer(products, many=True, context=self.context).data
