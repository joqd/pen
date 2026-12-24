from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.languages import get_content_language_codes, get_default_language, get_language_fallback_order


class TranslatableContentMixin:
    translation_fields = ('title', 'short_description', 'description')

    def get_translation(self, language=None):
        language = language or get_default_language()
        translations = list(self.translations.all())
        selected = next((item for item in translations if item.language == language), None)
        default = next((item for item in translations if item.language == get_default_language()), None)
        return selected, default

    def localized(self, field, language=None) -> str:
        translations = {translation.language: translation for translation in self.translations.all()}
        for code in get_language_fallback_order(language):
            translation = translations.get(code)
            value = getattr(translation, field, '') if translation else ''
            if value:
                return value
        return ''

    @property
    def title(self) -> str:
        return self.localized('title')

    @property
    def short_description(self) -> str:
        return self.localized('short_description')

    @property
    def description(self) -> str:
        return self.localized('description')

    def __str__(self) -> str:
        return self.title


class ContentTranslation(models.Model):
    language = models.CharField(_('language'), max_length=10, choices=settings.CONTENT_LANGUAGES)
    title = models.CharField(_('title'), max_length=255, blank=True)
    short_description = models.CharField(_('short description'), max_length=320, blank=True)
    description = models.TextField(_('description'), blank=True)

    class Meta:
        abstract = True


def _language_constraint(model_name: str):
    codes = get_content_language_codes()
    return models.CheckConstraint(
        condition=models.Q(language__in=codes),
        name=f'{model_name}_valid_language',
    )


class ProductTranslation(ContentTranslation):
    product = models.ForeignKey(
        'catalog.Product',
        on_delete=models.CASCADE,
        related_name='translations',
        verbose_name=_('product'),
    )

    class Meta:
        verbose_name = _('product translation')
        verbose_name_plural = _('product translations')
        ordering = ['language']
        constraints = [
            models.UniqueConstraint(fields=['product', 'language'], name='catalog_producttranslation_unique_language'),
            _language_constraint('catalog_producttranslation'),
        ]


class CategoryTranslation(ContentTranslation):
    category = models.ForeignKey(
        'catalog.Category',
        on_delete=models.CASCADE,
        related_name='translations',
        verbose_name=_('category'),
    )

    class Meta:
        verbose_name = _('category translation')
        verbose_name_plural = _('category translations')
        ordering = ['language']
        constraints = [
            models.UniqueConstraint(
                fields=['category', 'language'], name='catalog_categorytranslation_unique_language'
            ),
            _language_constraint('catalog_categorytranslation'),
        ]


class CollectionTranslation(ContentTranslation):
    collection = models.ForeignKey(
        'catalog.Collection',
        on_delete=models.CASCADE,
        related_name='translations',
        verbose_name=_('collection'),
    )

    class Meta:
        verbose_name = _('collection translation')
        verbose_name_plural = _('collection translations')
        ordering = ['language']
        constraints = [
            models.UniqueConstraint(
                fields=['collection', 'language'], name='catalog_collectiontranslation_unique_language'
            ),
            _language_constraint('catalog_collectiontranslation'),
        ]
