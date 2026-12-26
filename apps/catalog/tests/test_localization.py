from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import (
    Category,
    Collection,
    Product,
    ProductSize,
    ProductStatus,
    ProductTranslation,
    ProductVariant,
    Review,
    ReviewStatus,
)
from apps.catalog.serializers.product_create_serializer import ProductCreateSerializer


class CatalogLocalizationTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(slug='shirts')
        self.category.translations.create(
            language='fa',
            title='پیراهن',
            short_description='توضیح فارسی',
        )
        self.category.translations.create(
            language='en',
            title='Shirts',
            short_description='English description',
        )
        self.collection = Collection.objects.create(slug='summer')
        self.collection.translations.create(language='fa', title='تابستانه')
        self.collection.translations.create(language='en', title='Summer')

        self.product = Product.objects.create(
            slug='linen-shirt',
            category=self.category,
            status=ProductStatus.ACTIVE,
        )
        self.product.collections.add(self.collection)
        ProductTranslation.objects.create(
            product=self.product,
            language='fa',
            title='پیراهن کتان',
            short_description='کوتاه فارسی',
            description='توضیح فارسی',
        )
        ProductTranslation.objects.create(
            product=self.product,
            language='en',
            title='Linen shirt',
            short_description='Short English',
        )
        self.client = APIClient()

    def test_requested_language_does_not_fall_back_to_another_language(self):
        response = self.client.get('/api/products/?lang=en', HTTP_HOST='localhost')

        self.assertEqual(response.status_code, 200)
        item = response.json()['results'][0]
        self.assertEqual(item['title'], 'Linen shirt')
        self.assertEqual(item['short_description'], 'Short English')
        self.assertEqual(item['collections_list'], ['Summer'])

        response = self.client.get('/api/products/?lang=ru', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'], [])

        response = self.client.get(f'/api/products/{self.product.slug}/?lang=ru', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 404)

        response = self.client.get('/api/categories/?lang=ru', HTTP_HOST='localhost')
        self.assertEqual(response.json()['results'], [])

        response = self.client.get('/api/collections/?lang=ru', HTTP_HOST='localhost')
        self.assertEqual(response.json()['results'], [])
        self.assertEqual(self.product.localized('title', 'ru'), '')

    def test_products_without_requested_language_are_excluded(self):
        arabic_product = Product.objects.create(
            slug='arabic-coffee',
            category=self.category,
            status=ProductStatus.ACTIVE,
        )
        ProductTranslation.objects.create(
            product=arabic_product,
            language='ar',
            title='قهوة عربية',
            short_description='وصف عربي',
        )

        response = self.client.get('/api/products/?lang=fa', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['slug'] for item in response.json()['results']], [self.product.slug])

        response = self.client.get('/api/products/?lang=ar', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['slug'] for item in response.json()['results']], [arabic_product.slug])
        self.assertEqual(response.json()['results'][0]['title'], 'قهوة عربية')

        response = self.client.get(f'/api/products/{arabic_product.slug}/?lang=fa', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 404)

        response = self.client.get(f'/api/products/{self.product.slug}/?lang=ar', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 404)

    def test_category_detail_products_respect_requested_language(self):
        arabic_product = Product.objects.create(
            slug='arabic-coffee',
            category=self.category,
            status=ProductStatus.ACTIVE,
        )
        ProductTranslation.objects.create(
            product=arabic_product,
            language='ar',
            title='قهوة عربية',
        )

        response = self.client.get(f'/api/categories/{self.category.slug}/?lang=fa', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['slug'] for item in response.json()['products']], [self.product.slug])

        response = self.client.get(f'/api/categories/{self.category.slug}/?lang=ar', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 404)

    def test_invalid_language_is_rejected(self):
        response = self.client.get('/api/products/?lang=de', HTTP_HOST='localhost')

        self.assertEqual(response.status_code, 400)
        self.assertIn('lang', response.json())

    def test_translated_search_and_ordering(self):
        response = self.client.get('/api/products/?lang=en&search=linen', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['slug'], self.product.slug)

        response = self.client.get('/api/categories/?lang=en&ordering=title', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['title'], 'Shirts')

    def test_category_and_collection_translations(self):
        response = self.client.get(f'/api/categories/{self.category.slug}/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['title'], 'Shirts')

        response = self.client.get(f'/api/collections/{self.collection.slug}/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['title'], 'Summer')

    def test_product_create_accepts_default_and_extra_translations(self):
        serializer = ProductCreateSerializer(
            data={
                'title': 'محصول جدید',
                'short_description': 'کوتاه',
                'slug': 'new-product',
                'translations': {
                    'en': {'title': 'New product', 'short_description': 'Short'},
                },
            }
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        product = serializer.save()
        self.assertEqual(product.localized('title'), 'محصول جدید')
        self.assertEqual(product.localized('title', 'en'), 'New product')

    def test_product_reviews_use_requested_language(self):
        user = User.objects.create_user(phone='09120000001', full_name='Test User')
        Review.objects.create(
            user=user,
            product=self.product,
            rating=5,
            comment='Great',
            status=ReviewStatus.APPROVED,
        )

        response = self.client.get(f'/api/products/{self.product.slug}/reviews/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['product']['title'], 'Linen shirt')

        response = self.client.get('/api/reviews/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['product']['title'], 'Linen shirt')

        response = self.client.get('/api/reviews/?lang=fa', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['product']['title'], 'پیراهن کتان')

    def test_product_variant_endpoint_does_not_leak_default_language(self):
        size = ProductSize.objects.create(name='M', label='M')
        ProductVariant.objects.create(product=self.product, size=size, stock=3, is_active=True)

        response = self.client.get(f'/api/products/{self.product.slug}/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['title'], 'Linen shirt')
        self.assertEqual(response.json()['variants'][0]['size_name'], 'M')
