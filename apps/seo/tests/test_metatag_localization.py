from django.test import TestCase

from apps.catalog.models import Product
from apps.seo.models import MetaTag


class MetaTagLocalizationTests(TestCase):
    def test_localized_text_does_not_fall_back_to_another_language(self):
        product = Product.objects.create(slug='coffee')
        meta_tag = MetaTag.objects.create(product=product)
        meta_tag.translations.create(
            language='ar',
            title='قهوة',
            description='وصف عربي',
        )

        self.assertEqual(meta_tag.localized('title', 'fa'), '')
        self.assertEqual(meta_tag.localized('title', 'ar'), 'قهوة')
        self.assertEqual(meta_tag.localized('og_title', 'ar'), 'قهوة')
        self.assertEqual(meta_tag.localized('og_description', 'ar'), 'وصف عربي')
        self.assertEqual(meta_tag.localized('og_title', 'fa'), '')
