from rest_framework import serializers

from apps.seo.serializers.metatag_serializer import MetaTagSerializer
from apps.seo.views.schema_builders_view import BreadcrumbSchemaBuilder, ProductSchemaBuilder

from ..models import Category, Product, ProductImage, ProductSize, ProductVariant, SizeAttribute
from .audio_serializer import AudioSerializer
from .collection_serializer import CollectionListSerializer
from .localization import LocalizedContentSerializerMixin


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'media_kind', 'caption', 'alt_text', 'is_primary']
        read_only_fields = fields


class ProductVariantSizeAttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SizeAttribute
        fields = ['key', 'value', 'sort_order']


class ProductVariantSizeSerializer(serializers.ModelSerializer):
    attributes = ProductVariantSizeAttributeSerializer(many=True)

    class Meta:
        model = ProductSize
        fields = ['name', 'label', 'attributes']


class ProductVariantSerializer(serializers.ModelSerializer):
    size_name = serializers.CharField(source='size.name', read_only=True)
    size = ProductVariantSizeSerializer(read_only=True)
    price_usd = serializers.DecimalField(
        source='base_price_usd',
        max_digits=10,
        decimal_places=2,
        read_only=True,
    )
    compare_price_usd = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = ProductVariant
        fields = [
            'id',
            'sku',
            'size',
            'size_name',
            'price',
            'compare_price',
            'price_usd',
            'compare_price_usd',
            'stock',
            'is_active',
        ]
        read_only_fields = fields


class ProductListSerializer(LocalizedContentSerializerMixin, serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    short_description = serializers.SerializerMethodField()
    collections_list = serializers.SerializerMethodField()
    images = ProductImageSerializer(many=True, read_only=True)
    variants = ProductVariantSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            'id',
            'title',
            'slug',
            'short_description',
            'featured',
            'published_at',
            'images',
            'variants',
            'collections_list',
        ]
        read_only_fields = fields

    def get_title(self, obj) -> str:
        return self.localized(obj, 'title')

    def get_short_description(self, obj) -> str:
        return self.localized(obj, 'short_description')

    def get_collections_list(self, obj) -> list[str]:
        return [self.localized(collection, 'title') for collection in obj.collections.all()]


class CategoryMinimalSerializer(LocalizedContentSerializerMixin, serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    short_description = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ['id', 'title', 'slug', 'short_description', 'image', 'image_dark', 'is_active', 'parent']
        read_only_fields = fields

    def get_title(self, obj) -> str:
        return self.localized(obj, 'title')

    def get_short_description(self, obj) -> str:
        return self.localized(obj, 'short_description')


class ProductDetailSerializer(LocalizedContentSerializerMixin, serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    short_description = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    collections = CollectionListSerializer(many=True, read_only=True)
    category = CategoryMinimalSerializer(read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    audio = serializers.SerializerMethodField()
    variants = ProductVariantSerializer(many=True, read_only=True)
    is_in_wishlist = serializers.SerializerMethodField()
    meta_tag = MetaTagSerializer(read_only=True)
    json_ld = serializers.SerializerMethodField()
    breadcrumb_ld = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id',
            'title',
            'slug',
            'short_description',
            'description',
            'status',
            'published_at',
            'featured',
            'collections',
            'category',
            'images',
            'audio',
            'variants',
            'is_in_wishlist',
            'meta_tag',
            'json_ld',
            'breadcrumb_ld',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_title(self, obj) -> str:
        return self.localized(obj, 'title')

    def get_short_description(self, obj) -> str:
        return self.localized(obj, 'short_description')

    def get_description(self, obj) -> str:
        return self.localized(obj, 'description')

    def get_is_in_wishlist(self, obj) -> bool:
        request = self.context.get('request')

        if not request or not request.user.is_authenticated:
            return False

        return request.user.wishlist_items.filter(product_id=obj.id).exists()

    def get_audio(self, obj) -> dict | None:
        if not hasattr(obj, 'audio'):
            return None

        return AudioSerializer(
            obj.audio,
            context=self.context,
        ).data

    def get_json_ld(self, obj) -> dict:
        request = self.context.get('request')
        return ProductSchemaBuilder(
            obj,
            request=request,
            language=self.get_content_language(),
        ).to_json_ld()

    def get_breadcrumb_ld(self, obj) -> dict:
        request = self.context.get('request')
        return BreadcrumbSchemaBuilder.for_product(
            obj,
            request=request,
            language=self.get_content_language(),
        ).to_json_ld()
