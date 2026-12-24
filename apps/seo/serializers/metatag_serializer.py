from rest_framework import serializers

from apps.core.languages import get_context_language

from ..models.metatag_model import MetaTag


class MetaTagSerializer(serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    canonical_url = serializers.SerializerMethodField()
    og_title = serializers.SerializerMethodField()
    og_description = serializers.SerializerMethodField()

    class Meta:
        model = MetaTag
        fields = [
            'title',
            'description',
            'canonical_url',
            'is_indexable',
            'og_title',
            'og_description',
            'og_image',
            'twitter_card',
        ]
        read_only_fields = fields

    def _language(self) -> str:
        return get_context_language(self.context)

    def get_title(self, obj) -> str:
        return obj.localized('title', self._language())

    def get_description(self, obj) -> str:
        return obj.localized('description', self._language())

    def get_canonical_url(self, obj) -> str:
        return obj.localized('canonical_url', self._language())

    def get_og_title(self, obj) -> str:
        return obj.localized('og_title', self._language())

    def get_og_description(self, obj) -> str:
        return obj.localized('og_description', self._language())
