from rest_framework import serializers

from apps.seo.serializers.metatag_serializer import MetaTagSerializer
from apps.seo.views.schema_builders_view import BreadcrumbSchemaBuilder, CollectionSchemaBuilder

from ..models import Collection
from .localization import LocalizedContentSerializerMixin


class CollectionListSerializer(LocalizedContentSerializerMixin, serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    short_description = serializers.SerializerMethodField()

    class Meta:
        model = Collection
        fields = ['id', 'title', 'slug', 'short_description', 'image', 'image_dark', 'is_active', 'parent']
        read_only_fields = fields

    def get_title(self, obj) -> str:
        return self.localized(obj, 'title')

    def get_short_description(self, obj) -> str:
        return self.localized(obj, 'short_description')


class CollectionDetailSerializer(LocalizedContentSerializerMixin, serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    short_description = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    children = CollectionListSerializer(many=True, read_only=True)
    parent_detail = CollectionListSerializer(source='parent', read_only=True)
    meta_tag = MetaTagSerializer(read_only=True)
    json_ld = serializers.SerializerMethodField()
    breadcrumb_ld = serializers.SerializerMethodField()

    class Meta:
        model = Collection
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
        return CollectionSchemaBuilder(
            obj,
            request=self.context.get('request'),
            language=self.get_content_language(),
        ).to_json_ld()

    def get_breadcrumb_ld(self, obj) -> dict:
        return BreadcrumbSchemaBuilder.for_collection(
            obj,
            request=self.context.get('request'),
            language=self.get_content_language(),
        ).to_json_ld()
