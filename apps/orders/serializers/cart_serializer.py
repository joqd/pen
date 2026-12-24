from rest_framework import serializers

from ..models import Cart, CartItem


class AddCartItemSerializer(serializers.Serializer):
    sku = serializers.CharField(max_length=64)
    quantity = serializers.IntegerField(min_value=1)


class UpdateCartItemSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)


class CartItemSerializer(serializers.ModelSerializer):
    product_title = serializers.SerializerMethodField()
    sku = serializers.CharField(source='variant.sku', read_only=True)
    slug = serializers.CharField(source='variant.product.slug', read_only=True)
    compare_price = serializers.CharField(source='variant.compare_price', read_only=True)
    image = serializers.SerializerMethodField()
    available_stock = serializers.SerializerMethodField()
    size = serializers.CharField(source='variant.size.label', read_only=True)
    price = serializers.IntegerField(source='variant.price', read_only=True)
    price_usd = serializers.DecimalField(
        source='variant.base_price_usd',
        max_digits=10,
        decimal_places=2,
        read_only=True,
    )
    compare_price_usd = serializers.DecimalField(
        source='variant.compare_price_usd',
        max_digits=10,
        decimal_places=2,
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = CartItem
        fields = (
            'id',
            'sku',
            'slug',
            'image',
            'quantity',
            'product_title',
            'available_stock',
            'size',
            'price',
            'compare_price',
            'price_usd',
            'compare_price_usd',
        )

    def get_product_title(self, obj) -> str:
        return obj.variant.product.localized('title', self.context.get('content_language'))

    def get_image(self, obj) -> str | None:
        image = obj.variant.product.images.filter(is_primary=True).first() or obj.variant.product.images.first()

        if not image:
            return None

        request = self.context.get('request')
        if request:
            return request.build_absolute_uri(image.image.url)

        return image.image.url

    def get_available_stock(self, obj) -> int:
        return obj.variant.available_stock


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total_price = serializers.SerializerMethodField()

    class Meta:
        model = Cart
        fields = (
            'id',
            'token',
            'items',
            'total_price',
        )

    def get_total_price(self, obj) -> int:
        return sum(item.variant.price * item.quantity for item in obj.items.all())
