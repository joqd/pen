from django.db import transaction
from rest_framework import serializers

from ..models import ProductSize
from ..models.product_model import SizeAttribute


class SizeAttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SizeAttribute
        fields = ['id', 'key', 'value', 'sort_order']
        read_only_fields = ['id']


class ProductSizeSerializer(serializers.ModelSerializer):
    attributes = SizeAttributeSerializer(many=True, required=False)

    class Meta:
        model = ProductSize
        fields = ['id', 'name', 'label', 'is_active', 'attributes']
        read_only_fields = ['id']

    @transaction.atomic
    def create(self, validated_data):
        attributes = validated_data.pop('attributes', [])
        size = ProductSize.objects.create(**validated_data)
        SizeAttribute.objects.bulk_create([SizeAttribute(size=size, **attr) for attr in attributes])
        return size
