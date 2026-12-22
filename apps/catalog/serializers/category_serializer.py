from rest_framework import serializers

from apps.seo.serializers.metatag_serializer import MetaTagSerializer
from apps.seo.views.schema_builders_view import BreadcrumbSchemaBuilder, CategorySchemaBuilder

from ..models import Category
from .localization import LocalizedContentSerializerMixin
from .product_serializer import ProductListSerializer


class CategoryListSerializer(LocalizedContentSerializerMixin, serializers.ModelSerializer):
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


class CategoryDetailSerializer(LocalizedContentSerializerMixin, serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    short_description = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    children = CategoryListSerializer(many=True, read_only=True)
    parent_detail = CategoryListSerializer(source='parent', read_only=True)
    products = ProductListSerializer(many=True, read_only=True)
    meta_tag = MetaTagSerializer(read_only=True)
    json_ld = serializers.SerializerMethodField()
    breadcrumb_ld = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            'id',
            'title',
            'slug',
            'parent',
            'parent_detail',
            'short_description',
            'description',
            'is_active',
            'image',
            'image_dark',
            'children',
            'products',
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

    def get_json_ld(self, obj) -> dict:
        return CategorySchemaBuilder(
            obj,
            request=self.context.get('request'),
            language=self.get_content_language(),
        ).to_json_ld()

    def get_breadcrumb_ld(self, obj) -> dict:
        return BreadcrumbSchemaBuilder.for_category(
            obj,
            request=self.context.get('request'),
            language=self.get_content_language(),
        ).to_json_ld()
