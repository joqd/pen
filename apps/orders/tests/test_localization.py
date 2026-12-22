from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import Product, ProductSize, ProductStatus, ProductVariant
from apps.core.models import ExchangeRate
from apps.orders.models import Cart, CartItem, WishlistItem


class OrderLocalizationTests(TestCase):
    def setUp(self):
        cache.clear()
        ExchangeRate.objects.create(currency='USD', rate=100000, fetched_at=timezone.now())
        self.user = User.objects.create_user(phone='09120000002', full_name='Order User')
        self.product = Product.objects.create(slug='shirt', status=ProductStatus.ACTIVE)
        self.product.translations.create(language='fa', title='پیراهن')
        self.product.translations.create(language='en', title='Shirt')
        size = ProductSize.objects.create(name='M', label='M')
        self.variant = ProductVariant.objects.create(
            product=self.product,
            size=size,
            base_price_usd=10,
            stock=5,
            is_active=True,
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_cart_items_use_requested_language(self):
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, variant=self.variant, quantity=1)

        response = self.client.get('/api/cart/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['items'][0]['product_title'], 'Shirt')

        response = self.client.get('/api/cart/?lang=fa', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['items'][0]['product_title'], 'پیراهن')

    def test_wishlist_items_use_requested_language(self):
        WishlistItem.objects.create(user=self.user, product=self.product)

        response = self.client.get('/api/wishlist/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]['title'], 'Shirt')

        response = self.client.get('/api/wishlist/?lang=fa', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]['title'], 'پیراهن')

    def test_invalid_language_is_rejected_for_localized_endpoints(self):
        response = self.client.get('/api/wishlist/?lang=de', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 400)
        self.assertIn('lang', response.json())
