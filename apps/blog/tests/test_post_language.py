from django.test import TestCase
from rest_framework.test import APIClient

from apps.blog.models import Post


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
