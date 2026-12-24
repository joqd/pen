from django.db import transaction
from rest_framework import serializers

from apps.core.languages import get_content_language_codes, get_default_language

from ..models.metatag_model import META_TAG_TRANSLATION_FIELDS, MetaTag
from .metatag_serializer import MetaTagSerializer

TARGET_FIELDS = ('product', 'category', 'collection', 'post')


class MetaTagTranslationInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=60, required=False, allow_blank=True)
    description = serializers.CharField(max_length=160, required=False, allow_blank=True)
    canonical_url = serializers.URLField(max_length=200, required=False, allow_blank=True)
    og_title = serializers.CharField(max_length=95, required=False, allow_blank=True)
    og_description = serializers.CharField(max_length=200, required=False, allow_blank=True)


class MetaTagCreateSerializer(serializers.ModelSerializer):
    title = serializers.CharField(max_length=60, required=False, allow_blank=True)
    description = serializers.CharField(max_length=160, required=False, allow_blank=True)
    canonical_url = serializers.URLField(max_length=200, required=False, allow_blank=True)
    og_title = serializers.CharField(max_length=95, required=False, allow_blank=True)
    og_description = serializers.CharField(max_length=200, required=False, allow_blank=True)
    translations = serializers.DictField(
        child=MetaTagTranslationInputSerializer(),
        required=False,
        write_only=True,
        help_text=(
            'Optional translations keyed by content language code (e.g. {"en": {"title": "...", '
            '"description": "...", "canonical_url": "...", "og_title": "...", "og_description": "..."}}). '
            'Top-level fields are written as the default content language.'
        ),
    )

    class Meta:
        model = MetaTag
        fields = [
            'id',
            *TARGET_FIELDS,
            'title',
            'description',
            'canonical_url',
            'og_title',
            'og_description',
            'translations',
            'is_indexable',
            'og_image',
            'twitter_card',
        ]
        read_only_fields = ['id']

    def validate_translations(self, value):
        allowed = set(get_content_language_codes())
        invalid = sorted(set(value) - allowed)
        if invalid:
            raise serializers.ValidationError(f'Unsupported languages: {", ".join(invalid)}.')
        return value

    def validate(self, attrs):
        targets = [name for name in TARGET_FIELDS if attrs.get(name) is not None]
        if len(targets) != 1:
            raise serializers.ValidationError(f'Exactly one of {", ".join(TARGET_FIELDS)} must be provided.')

        translations = attrs.pop('translations', {})
        default_language = get_default_language()
        default_translation = translations.pop(default_language, {})
        for field in META_TAG_TRANSLATION_FIELDS:
            flat_value = attrs.get(field) or ''
            nested_value = default_translation.get(field) or ''
            if flat_value and nested_value and flat_value != nested_value:
                raise serializers.ValidationError({field: 'Value is provided both directly and in translations.'})
            attrs[field] = flat_value or nested_value
        attrs['translations'] = translations
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        translations = validated_data.pop('translations', {})
        default_language = get_default_language()
        default_values = {
            field: validated_data.pop(field, '') or '' for field in META_TAG_TRANSLATION_FIELDS
        }

        meta_tag = MetaTag.objects.create(**validated_data)
        if any(default_values.values()):
            meta_tag.translations.create(language=default_language, **default_values)
        for language, translation_data in translations.items():
            values = {
                field: translation_data.get(field) or '' for field in META_TAG_TRANSLATION_FIELDS
            }
            if any(values.values()):
                meta_tag.translations.create(language=language, **values)
        return meta_tag

    def to_representation(self, instance):
        data = {
            'id': instance.pk,
            **{name: getattr(instance, f'{name}_id') for name in TARGET_FIELDS},
        }
        data.update(MetaTagSerializer(instance, context=self.context).data)
        return data
