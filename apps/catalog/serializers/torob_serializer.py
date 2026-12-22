from rest_framework import serializers


class TorobProductSerializer(serializers.Serializer):
    page_unique = serializers.CharField()
    page_url = serializers.URLField()
    product_group_id = serializers.CharField()
    title = serializers.CharField()
    subtitle = serializers.CharField(allow_null=True)
    current_price = serializers.IntegerField()
    old_price = serializers.IntegerField(allow_null=True)
    availability = serializers.BooleanField()
    category_name = serializers.CharField(allow_null=True)
    image_links = serializers.ListField(child=serializers.URLField())
    short_desc = serializers.CharField(allow_null=True)
    spec = serializers.DictField()
    guarantee = serializers.CharField(allow_null=True)
    date_added = serializers.DateTimeField()
    date_updated = serializers.DateTimeField()


class TorobResponseSerializer(serializers.Serializer):
    api_version = serializers.CharField()
    current_page = serializers.IntegerField(required=False)
    total = serializers.IntegerField(allow_null=True, required=False)
    max_pages = serializers.IntegerField(allow_null=True, required=False)
    next_cursor = serializers.CharField(allow_null=True, required=False)
    products = TorobProductSerializer(many=True)


class TorobRequestSerializer(serializers.Serializer):
    page_urls = serializers.ListField(child=serializers.CharField(), required=False)
    page_uniques = serializers.ListField(child=serializers.CharField(), required=False)
    page = serializers.IntegerField(min_value=1, required=False)
    sort = serializers.CharField(required=False)
    cursor = serializers.CharField(required=False)
