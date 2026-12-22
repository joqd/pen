from django.test import TestCase
from rest_framework.test import APIClient

from apps.blog.models import Post
from apps.catalog.models import Category, Collection, Product, ProductSize, ProductStatus, ProductVariant


class PostLanguageTests(TestCase):
    def setUp(self):
        self.arabic_post = Post.objects.create(
            title='مقال عربي',
            language='ar',
            content='محتوى عربي',
            status=Post.Status.PUBLISHED,
        )
        self.persian_post = Post.objects.create(
            title='مقاله فارسی',
            language='fa',
            content='محتوای فارسی',
            status=Post.Status.PUBLISHED,
        )
        self.client = APIClient()

    def test_list_is_filtered_by_requested_language(self):
        response = self.client.get('/api/blog/posts/?lang=ar', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        results = response.json()['results']
        self.assertEqual([item['slug'] for item in results], [self.arabic_post.slug])

        response = self.client.get('/api/blog/posts/', HTTP_HOST='localhost')
        results = response.json()['results']
        self.assertEqual([item['slug'] for item in results], [self.persian_post.slug])

    def test_detail_only_resolves_in_post_language(self):
        response = self.client.get(
            f'/api/blog/posts/{self.arabic_post.slug}/?lang=ar',
            HTTP_HOST='localhost',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['language'], 'ar')

        response = self.client.get(
            f'/api/blog/posts/{self.arabic_post.slug}/?lang=fa',
            HTTP_HOST='localhost',
        )
        self.assertEqual(response.status_code, 404)

    def test_sitemap_is_filtered_by_language(self):
        response = self.client.get('/api/seo/sitemap/posts/?lang=ar', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['slug'] for item in response.json()], [self.arabic_post.slug])

    def test_post_category_and_related_products_use_requested_language(self):
        category = Category.objects.create(slug='shirts')
        category.translations.create(language='fa', title='پیراهن')
        category.translations.create(language='en', title='Shirts')
        collection = Collection.objects.create(slug='summer')
        collection.translations.create(language='fa', title='تابستانه')
        collection.translations.create(language='en', title='Summer')
        product = Product.objects.create(slug='linen-shirt', status=ProductStatus.ACTIVE, featured=True)
        product.translations.create(language='fa', title='پیراهن کتان')
        product.translations.create(language='en', title='Linen shirt')
        product.collections.add(collection)
        size = ProductSize.objects.create(name='M', label='M')
        ProductVariant.objects.create(product=product, size=size, stock=5, is_active=True)
        post = Post.objects.create(
            title='English post',
            language='en',
            content='English content',
            category=category,
            status=Post.Status.PUBLISHED,
        )
        post.collections.add(collection)

        response = self.client.get('/api/blog/posts/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        item = response.json()['results'][0]
        self.assertEqual(item['slug'], post.slug)
        self.assertEqual(item['category'], 'Shirts')

        response = self.client.get(f'/api/blog/posts/{post.slug}/?lang=en', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        related = response.json()['related_products']
        self.assertEqual(related[0]['title'], 'Linen shirt')
        self.assertEqual(related[0]['collections_list'], ['Summer'])
