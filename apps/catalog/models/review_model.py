from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from .product_model import Product

User = get_user_model()


class ReviewStatus(models.TextChoices):
    PENDING = 'pending', _('pending')
    APPROVED = 'approved', _('approved')
    REJECTED = 'rejected', _('rejected')


class Review(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reviews', verbose_name=_('user'))
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='reviews',
        null=True,
        blank=True,
        verbose_name=_('product'),
    )
    post = models.ForeignKey(
        'blog.Post',
        on_delete=models.CASCADE,
        related_name='reviews',
        null=True,
        blank=True,
        verbose_name=_('post'),
    )
    rating = models.PositiveSmallIntegerField(_('rating'), validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(_('comment'))
    status = models.CharField(_('status'), max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)

    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    class Meta:
        verbose_name = _('review')
        verbose_name_plural = _('reviews')
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(product__isnull=False, post__isnull=True)
                    | models.Q(product__isnull=True, post__isnull=False)
                ),
                name='review_exactly_one_target',
            ),
            models.UniqueConstraint(
                fields=['user', 'product'],
                condition=models.Q(product__isnull=False),
                name='unique_user_product_review',
            ),
            models.UniqueConstraint(
                fields=['user', 'post'],
                condition=models.Q(post__isnull=False),
                name='unique_user_post_review',
            ),
        ]
        indexes = [
            models.Index(fields=['product', 'status']),
            models.Index(fields=['post', 'status']),
            models.Index(fields=['status', 'created_at']),
        ]

    def clean(self):
        super().clean()
        if (self.product_id is None) == (self.post_id is None):
            raise ValidationError(_('A review must target exactly one product or post.'))

    def __str__(self):
        target = self.product if self.product_id else self.post
        return f'{self.user} -> {target} ({self.rating})'
