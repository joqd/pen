from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.blog.models import Post
from apps.catalog.models import Product, ProductStatus, Review, ReviewStatus


class ReviewAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(phone='09120000001', full_name='First User')
        self.other_user = User.objects.create_user(phone='09120000002', full_name='Second User')
        self.staff_user = User.objects.create_user(phone='09120000003', full_name='Staff User', is_staff=True)
        self.product = Product.objects.create(slug='linen-shirt', status=ProductStatus.ACTIVE)
        self.post = Post.objects.create(
            title='Summer collection',
            content='Post content',
            status=Post.Status.PUBLISHED,
            allow_comments=True,
        )
        self.client = APIClient()

    def post_review(self, post, user=None, status=ReviewStatus.PENDING):
        return Review.objects.create(
            user=user or self.user,
            post=post,
            rating=4,
            comment='Post review',
            status=status,
        )

    def product_review(self, user=None, status=ReviewStatus.PENDING):
        return Review.objects.create(
            user=user or self.user,
            product=self.product,
            rating=5,
            comment='Product review',
            status=status,
        )

    def test_create_product_review(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            '/api/reviews/',
            {'product': self.product.slug, 'rating': 5, 'comment': 'Great product.'},
            format='json',
            HTTP_HOST='localhost',
        )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['product']['slug'], self.product.slug)
        self.assertIsNone(data['post'])
        self.assertEqual(data['status'], ReviewStatus.PENDING)

    def test_create_post_review(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            '/api/reviews/',
            {'post': self.post.slug, 'rating': 4, 'comment': 'Useful article.'},
            format='json',
            HTTP_HOST='localhost',
        )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertIsNone(data['product'])
        self.assertEqual(data['post'], {'id': self.post.id, 'title': self.post.title, 'slug': self.post.slug})
        self.assertEqual(data['status'], ReviewStatus.PENDING)
        review = Review.objects.get(pk=data['id'])
        self.assertEqual(review.user, self.user)
        self.assertEqual(review.post, self.post)
        self.assertIsNone(review.product)

    def test_rejects_unavailable_post_targets(self):
        draft_post = Post.objects.create(
            title='Draft post',
            content='Draft content',
            status=Post.Status.DRAFT,
        )
        closed_post = Post.objects.create(
            title='Closed post',
            content='Closed content',
            status=Post.Status.PUBLISHED,
            allow_comments=False,
        )
        future_post = Post.objects.create(
            title='Future post',
            content='Future content',
            status=Post.Status.PUBLISHED,
            published_at=timezone.now() + timedelta(days=1),
        )
        self.client.force_authenticate(self.user)

        for post in (draft_post, closed_post, future_post):
            with self.subTest(post=post.title):
                response = self.client.post(
                    '/api/reviews/',
                    {'post': post.slug, 'rating': 4, 'comment': 'Not allowed.'},
                    format='json',
                    HTTP_HOST='localhost',
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn('post', response.json())

    def test_requires_exactly_one_target(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            '/api/reviews/',
            {'rating': 5, 'comment': 'Missing target.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('non_field_errors', response.json())

        response = self.client.post(
            '/api/reviews/',
            {
                'product': self.product.slug,
                'post': self.post.slug,
                'rating': 5,
                'comment': 'Two targets.',
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('non_field_errors', response.json())

    def test_allows_one_review_per_target_and_prevents_duplicates(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            '/api/reviews/',
            {'product': self.product.slug, 'rating': 5, 'comment': 'Product review.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(response.status_code, 201)

        response = self.client.post(
            '/api/reviews/',
            {'product': self.product.slug, 'rating': 4, 'comment': 'Duplicate product review.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('product', response.json())

        response = self.client.post(
            '/api/reviews/',
            {'post': self.post.slug, 'rating': 4, 'comment': 'Post review.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(response.status_code, 201)

        response = self.client.post(
            '/api/reviews/',
            {'post': self.post.slug, 'rating': 4, 'comment': 'Duplicate post review.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('post', response.json())

    def test_update_post_review_resets_status(self):
        review = self.post_review(self.post, status=ReviewStatus.APPROVED)
        self.client.force_authenticate(self.user)

        response = self.client.patch(
            f'/api/reviews/{review.id}/',
            {'rating': 3, 'comment': 'Updated comment.'},
            format='json',
            HTTP_HOST='localhost',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], ReviewStatus.PENDING)
        review.refresh_from_db()
        self.assertEqual(review.rating, 3)
        self.assertEqual(review.post, self.post)
        self.assertIsNone(review.product)

    def test_filter_post_respects_visibility(self):
        approved = self.post_review(self.post, user=self.other_user, status=ReviewStatus.APPROVED)
        pending = self.post_review(self.post, user=self.user, status=ReviewStatus.PENDING)
        self.post_review(self.post, user=self.staff_user, status=ReviewStatus.REJECTED)

        response = self.client.get(f'/api/reviews/?post={self.post.slug}', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()['results']], [approved.id])

        self.client.force_authenticate(self.user)
        response = self.client.get(f'/api/reviews/?post={self.post.slug}', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item['id'] for item in response.json()['results']},
            {approved.id, pending.id},
        )

        self.client.force_authenticate(self.staff_user)
        response = self.client.get(f'/api/reviews/?post={self.post.slug}', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()['results']), 3)

    def test_filter_user_returns_all_visible_reviews_across_targets(self):
        approved_product = self.product_review(user=self.user, status=ReviewStatus.APPROVED)
        pending_post = self.post_review(self.post, user=self.user, status=ReviewStatus.PENDING)
        self.product_review(user=self.other_user, status=ReviewStatus.APPROVED)

        response = self.client.get(f'/api/reviews/?user={self.user.id}', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()['results']], [approved_product.id])

        self.client.force_authenticate(self.user)
        response = self.client.get(f'/api/reviews/?user={self.user.id}', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item['id'] for item in response.json()['results']},
            {approved_product.id, pending_post.id},
        )

        self.client.force_authenticate(self.other_user)
        response = self.client.get(f'/api/reviews/?user={self.user.id}', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()['results']], [approved_product.id])

        self.client.force_authenticate(self.staff_user)
        response = self.client.get(f'/api/reviews/?user={self.user.id}', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()['results']), 2)

    def test_invalid_user_filter_returns_bad_request(self):
        response = self.client.get('/api/reviews/?user=not-an-id', HTTP_HOST='localhost')

        self.assertEqual(response.status_code, 400)
        self.assertIn('user', response.json())
