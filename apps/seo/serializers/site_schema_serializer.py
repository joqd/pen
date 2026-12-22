from rest_framework import serializers


class SiteSchemaSerializer(serializers.Serializer):
    organization = serializers.DictField()
    website = serializers.DictField()
