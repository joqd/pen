from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.languages import get_content_language_codes, get_default_language

META_TAG_TRANSLATION_FIELDS = ('title', 'description', 'canonical_url', 'og_title', 'og_description')


class MetaTag(models.Model):
    class TwitterCard(models.TextChoices):
        SUMMARY = 'summary', _('Summary')
        SUMMARY_LARGE_IMAGE = 'summary_large_image', _('Summary Large Image')

    product = models.OneToOneField(
        'catalog.Product',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='meta_tag',
        verbose_name=_('product'),
    )
    category = models.OneToOneField(
        'catalog.Category',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='meta_tag',
        verbose_name=_('category'),
    )
    collection = models.OneToOneField(
        'catalog.Collection',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='meta_tag',
        verbose_name=_('collection'),
    )
    post = models.OneToOneField(
        'blog.Post',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='meta_tag',
        verbose_name=_('post'),
    )

    is_indexable = models.BooleanField(_('is indexable'), default=True)
    og_image = models.ImageField(_('og image'), upload_to='seo/og/', blank=True, null=True)
    twitter_card = models.CharField(
        max_length=32,
        choices=TwitterCard.choices,
        default=TwitterCard.SUMMARY_LARGE_IMAGE,
        verbose_name=_('twitter card'),
    )

    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    class Meta:
        verbose_name = _('metatag')
        verbose_name_plural = _('metatags')
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(product__isnull=False, category__isnull=True, collection__isnull=True, post__isnull=True)
                    | models.Q(product__isnull=True, category__isnull=False, collection__isnull=True, post__isnull=True)
                    | models.Q(product__isnull=True, category__isnull=True, collection__isnull=False, post__isnull=True)
                    | models.Q(product__isnull=True, category__isnull=True, collection__isnull=True, post__isnull=False)
                ),
                name='metatag_exactly_one_target',
            )
        ]

    def _target_ids(self):
        return [t for t in (self.product_id, self.category_id, self.collection_id, self.post_id) if t is not None]

    def clean(self):
        if len(self._target_ids()) > 1:
            raise ValidationError(_('Only one of product/category/collection/post can be set.'))

    def get_translation(self, language=None):
        language = language or get_default_language()
        translations = list(self.translations.all())
        selected = next((item for item in translations if item.language == language), None)
        default = next((item for item in translations if item.language == get_default_language()), None)
        return selected, default

    def localized(self, field: str, language=None) -> str:
        selected, default = self.get_translation(language)
        value = getattr(selected, field, '') if selected else ''
        if not value and field in ('og_title', 'og_description'):
            base_field = 'title' if field == 'og_title' else 'description'
            value = getattr(selected, base_field, '') if selected else ''
        if value:
            return value
        value = getattr(default, field, '') if default else ''
        if not value and field in ('og_title', 'og_description'):
            base_field = 'title' if field == 'og_title' else 'description'
            value = getattr(default, base_field, '') if default else ''
        return value

    def __str__(self):
        target = self.product or self.category or self.collection or self.post
        return str(target) if target else str(self.pk)


class MetaTagTranslation(models.Model):
    meta_tag = models.ForeignKey(
        MetaTag,
        on_delete=models.CASCADE,
        related_name='translations',
        verbose_name=_('metatag'),
    )
    language = models.CharField(_('language'), max_length=10, choices=settings.CONTENT_LANGUAGES)
    title = models.CharField(_('title'), max_length=60, blank=True)
    description = models.CharField(_('description'), max_length=160, blank=True)
    canonical_url = models.URLField(_('canonical url'), blank=True)
    og_title = models.CharField(_('og title'), max_length=95, blank=True)
    og_description = models.CharField(_('og description'), max_length=200, blank=True)

    class Meta:
        verbose_name = _('metatag translation')
        verbose_name_plural = _('metatag translations')
        ordering = ['language']
        constraints = [
            models.UniqueConstraint(fields=['meta_tag', 'language'], name='seo_metatagtranslation_unique_language'),
            models.CheckConstraint(
                condition=models.Q(language__in=get_content_language_codes()),
                name='seo_metatagtranslation_valid_language',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.og_title:
            self.og_title = self.title
        if not self.og_description:
            self.og_description = self.description
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.meta_tag_id}:{self.language}'
