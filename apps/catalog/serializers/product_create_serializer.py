import base64
import binascii
import io
import uuid

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image
from rest_framework import serializers

from apps.core.languages import get_content_language_codes, get_default_language

from ..models import (
    Category,
    Collection,
    Product,
    ProductImage,
    ProductSize,
    ProductTranslation,
    ProductVariant,
)
from ..models.product_model import ProductStatus


class Base64ImageField(serializers.ImageField):
    """Accepts a base64 string or a data URI ("data:image/png;base64,...")."""

    MAX_BYTES = 5 * 1024 * 1024

    def to_internal_value(self, data):
        if isinstance(data, str):
            if ';base64,' in data:
                data = data.split(';base64,', 1)[1]
            try:
                raw = base64.b64decode(data, validate=True)
            except (binascii.Error, ValueError):
                self.fail('invalid_image')

            if len(raw) > self.MAX_BYTES:
                raise serializers.ValidationError('Image is too large (max 5MB).')

            try:
                with Image.open(io.BytesIO(raw)) as img:
                    fmt = (img.format or '').lower()
            except Exception:
                self.fail('invalid_image')

            ext = 'jpg' if fmt == 'jpeg' else fmt
            data = ContentFile(raw, name=f'{uuid.uuid4().hex}.{ext}')

        return super().to_internal_value(data)


class ProductImageCreateSerializer(serializers.ModelSerializer):
    image = Base64ImageField()
    alt_text = serializers.CharField(max_length=255, required=False, allow_blank=True)

    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'media_kind', 'caption', 'alt_text', 'is_primary']
        read_only_fields = ['id']


class ProductVariantCreateSerializer(serializers.ModelSerializer):
    size = serializers.PrimaryKeyRelatedField(queryset=ProductSize.objects.filter(is_active=True))

    class Meta:
        model = ProductVariant
        fields = ['id', 'sku', 'size', 'base_price_usd', 'compare_price_usd', 'stock', 'is_active']
        read_only_fields = ['id', 'sku']

    def validate(self, attrs):
        base = attrs.get('base_price_usd')
        compare = attrs.get('compare_price_usd')
        if compare is not None and base is not None and compare < base:
            raise serializers.ValidationError(
                {'compare_price_usd': 'Compare price must be greater than or equal to base price.'}
            )
        return attrs


class ProductTranslationInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False, allow_blank=True)
    short_description = serializers.CharField(max_length=320, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)


class ProductCreateSerializer(serializers.ModelSerializer):
    title = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        help_text='Title in the default content language.',
    )
    short_description = serializers.CharField(
        max_length=320,
        required=False,
        allow_blank=True,
        help_text='Short description in the default content language.',
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text='Description in the default content language.',
    )
    translations = serializers.DictField(
        child=ProductTranslationInputSerializer(),
        required=False,
        write_only=True,
        help_text=(
            'Optional translations keyed by content language code (e.g. {"en": {"title": "...", '
            '"short_description": "...", "description": "..."}}). Values for the default language '
            'may be omitted here if provided in the top-level fields.'
        ),
    )
    slug = serializers.SlugField(max_length=255, required=False, allow_unicode=True)
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all(), required=False, allow_null=True)
    collections = serializers.PrimaryKeyRelatedField(queryset=Collection.objects.all(), many=True, required=False)
    variants = ProductVariantCreateSerializer(many=True, required=False)
    images = ProductImageCreateSerializer(many=True, required=False)

    class Meta:
        model = Product
        fields = [
            'id',
            'title',
            'slug',
            'short_description',
            'description',
            'translations',
            'category',
            'collections',
            'status',
            'featured',
            'variants',
            'images',
        ]
        read_only_fields = ['id']

    def validate_translations(self, value):
        allowed = set(get_content_language_codes())
        invalid = sorted(set(value) - allowed)
        if invalid:
            raise serializers.ValidationError(f'Unsupported languages: {", ".join(invalid)}.')
        return value

    def validate(self, attrs):
        translations = attrs.pop('translations', {})
        default_language = get_default_language()
        default_translation = translations.pop(default_language, {})
        for field in ('title', 'short_description', 'description'):
            flat_value = attrs.get(field) or ''
            nested_value = default_translation.get(field) or ''
            if flat_value and nested_value and flat_value != nested_value:
                raise serializers.ValidationError({field: 'Value is provided both directly and in translations.'})
            attrs[field] = flat_value or nested_value
        if not attrs.get('title'):
            raise serializers.ValidationError({'title': 'Default-language title is required.'})
        attrs['translations'] = translations
        return attrs

    def validate_slug(self, value):
        if Product.objects.filter(slug=value).exists():
            raise serializers.ValidationError('A product with this slug already exists.')
        return value

    def validate_variants(self, variants):
        sizes = [v['size'].pk for v in variants]
        if len(sizes) != len(set(sizes)):
            raise serializers.ValidationError('Each size can only be used once per product.')
        return variants

    def validate_images(self, images):
        if sum(1 for i in images if i.get('is_primary')) > 1:
            raise serializers.ValidationError('Only one image can be primary.')
        return images

    @staticmethod
    def _unique_slug(title):
        base = (slugify(title, allow_unicode=True) or 'product')[:240]
        slug = base
        counter = 2
        while Product.objects.filter(slug=slug).exists():
            slug = f'{base}-{counter}'
            counter += 1
        return slug

    @transaction.atomic
    def create(self, validated_data):
        variants_data = validated_data.pop('variants', [])
        collections = validated_data.pop('collections', [])
        images_data = validated_data.pop('images', [])
        translations_data = validated_data.pop('translations', {})
        default_language = get_default_language()
        default_translation = {
            field: validated_data.pop(field, '') for field in ('title', 'short_description', 'description')
        }

        if not validated_data.get('slug'):
            validated_data['slug'] = self._unique_slug(default_translation['title'])

        if validated_data.get('status') == ProductStatus.ACTIVE:
            validated_data['published_at'] = timezone.now()

        product = Product.objects.create(**validated_data)
        ProductTranslation.objects.create(product=product, language=default_language, **default_translation)
        for language, translation_data in translations_data.items():
            if any(translation_data.values()):
                ProductTranslation.objects.create(product=product, language=language, **translation_data)
        if collections:
            product.collections.set(collections)

        for variant_data in variants_data:
            ProductVariant.objects.create(product=product, **variant_data)

        has_primary = any(i.get('is_primary') for i in images_data)
        for index, image_data in enumerate(images_data):
            if not image_data.get('alt_text'):
                image_data['alt_text'] = default_translation['title']  # alt_text is required on the model
            kind = image_data.get('media_kind', ProductImage.MediaKind.GALLERY)
            if not has_primary and kind == ProductImage.MediaKind.GALLERY:
                image_data['is_primary'] = True  # first gallery image becomes primary
                has_primary = True
            ProductImage.objects.create(product=product, sort_order=index, **image_data)

        return product
