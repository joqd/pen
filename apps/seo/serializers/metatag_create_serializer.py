from rest_framework import serializers

from .metatag_serializer import MetaTagSerializer

TARGET_FIELDS = ('product', 'category', 'collection', 'post')


class MetaTagCreateSerializer(MetaTagSerializer):
    class Meta(MetaTagSerializer.Meta):
        fields = ['id', *TARGET_FIELDS, *MetaTagSerializer.Meta.fields]
        read_only_fields = ['id']

    def validate(self, attrs):
        targets = [name for name in TARGET_FIELDS if attrs.get(name) is not None]
        if len(targets) != 1:
            raise serializers.ValidationError(f'Exactly one of {", ".join(TARGET_FIELDS)} must be provided.')
        return attrs
