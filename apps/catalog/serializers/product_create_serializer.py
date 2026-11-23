from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import serializers

from ..models import Category, Collection, Product, ProductSize, ProductVariant
from ..models.product_model import ProductStatus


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


class ProductCreateSerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(max_length=255, required=False, allow_unicode=True)
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all(), required=False, allow_null=True)
    collections = serializers.PrimaryKeyRelatedField(queryset=Collection.objects.all(), many=True, required=False)
    variants = ProductVariantCreateSerializer(many=True, required=False)

    class Meta:
        model = Product
        fields = [
            'id',
            'title',
            'slug',
            'short_description',
            'description',
            'category',
            'collections',
            'status',
            'featured',
            'variants',
        ]
        read_only_fields = ['id']

    def validate_slug(self, value):
        if Product.objects.filter(slug=value).exists():
            raise serializers.ValidationError('A product with this slug already exists.')
        return value

    def validate_variants(self, variants):
        sizes = [v['size'].pk for v in variants]
        if len(sizes) != len(set(sizes)):
            raise serializers.ValidationError('Each size can only be used once per product.')
        return variants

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

        if not validated_data.get('slug'):
            validated_data['slug'] = self._unique_slug(validated_data['title'])

        if validated_data.get('status') == ProductStatus.ACTIVE:
            validated_data['published_at'] = timezone.now()

        product = Product.objects.create(**validated_data)
        if collections:
            product.collections.set(collections)

        for variant_data in variants_data:
            ProductVariant.objects.create(product=product, **variant_data)

        return product
