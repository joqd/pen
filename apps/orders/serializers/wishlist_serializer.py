from rest_framework import serializers

from ..models import WishlistItem


class AddWishlistItemSerializer(serializers.Serializer):
    slug = serializers.SlugField()


class WishlistItemSerializer(serializers.ModelSerializer):
    slug = serializers.CharField(source='product.slug', read_only=True)
    title = serializers.SerializerMethodField()

    class Meta:
        model = WishlistItem
        fields = ('slug', 'title', 'created_at')

    def get_title(self, obj) -> str:
        return obj.product.localized('title', self.context.get('content_language'))


class WishlistSerializer(serializers.Serializer):
    items = WishlistItemSerializer(many=True, read_only=True)
