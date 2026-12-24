from django import forms
from django.utils.translation import gettext_lazy as _
from unfold.admin import StackedInline
from unfold.widgets import UnfoldAdminTextareaWidget, UnfoldAdminTextInputWidget

from apps.core.languages import get_content_language_codes, get_default_language

from ..models.metatag_model import MetaTag

META_TRANSLATION_FIELDS = ('title', 'description', 'canonical_url', 'og_title', 'og_description')
META_FIELD_MAX_LENGTHS = {
    'title': 60,
    'description': 160,
    'canonical_url': 200,
    'og_title': 95,
    'og_description': 200,
}
META_FIELD_LABELS = {
    'title': 'عنوان',
    'description': 'توضیحات',
    'canonical_url': 'لینک کنونیکال',
    'og_title': 'عنوان Open Graph',
    'og_description': 'توضیحات Open Graph',
}
LANGUAGE_LABELS = {
    'fa': 'فارسی',
    'en': 'انگلیسی',
    'ru': 'روسی',
    'ar': 'عربی',
}


def _meta_field(field: str, language: str):
    label = f'{META_FIELD_LABELS[field]} ({LANGUAGE_LABELS.get(language, language)})'
    widget = (
        UnfoldAdminTextareaWidget(attrs={'rows': 2})
        if field in ('description', 'og_description')
        else UnfoldAdminTextInputWidget()
    )
    field_class = forms.URLField if field == 'canonical_url' else forms.CharField
    return field_class(
        label=label,
        max_length=META_FIELD_MAX_LENGTHS[field],
        required=False,
        widget=widget,
    )


def _translation_fields(language: str) -> tuple[str, ...]:
    return tuple(f'{field}_{language}' for field in META_TRANSLATION_FIELDS)


class MetaTagAdminForm(forms.ModelForm):
    title_fa = _meta_field('title', 'fa')
    description_fa = _meta_field('description', 'fa')
    canonical_url_fa = _meta_field('canonical_url', 'fa')
    og_title_fa = _meta_field('og_title', 'fa')
    og_description_fa = _meta_field('og_description', 'fa')
    title_en = _meta_field('title', 'en')
    description_en = _meta_field('description', 'en')
    canonical_url_en = _meta_field('canonical_url', 'en')
    og_title_en = _meta_field('og_title', 'en')
    og_description_en = _meta_field('og_description', 'en')
    title_ru = _meta_field('title', 'ru')
    description_ru = _meta_field('description', 'ru')
    canonical_url_ru = _meta_field('canonical_url', 'ru')
    og_title_ru = _meta_field('og_title', 'ru')
    og_description_ru = _meta_field('og_description', 'ru')
    title_ar = _meta_field('title', 'ar')
    description_ar = _meta_field('description', 'ar')
    canonical_url_ar = _meta_field('canonical_url', 'ar')
    og_title_ar = _meta_field('og_title', 'ar')
    og_description_ar = _meta_field('og_description', 'ar')

    class Meta:
        model = MetaTag
        fields = ('is_indexable', 'og_image', 'twitter_card')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        existing = {}
        if self.instance and self.instance.pk:
            existing = {translation.language: translation for translation in self.instance.translations.all()}
        for language in get_content_language_codes():
            translation = existing.get(language)
            for field in META_TRANSLATION_FIELDS:
                name = f'{field}_{language}'
                if name in self.fields:
                    self.fields[name].initial = getattr(translation, field, '') if translation else ''
                    self.fields[name].required = False

    def save_translations(self, meta_tag: MetaTag) -> None:
        if not meta_tag or not meta_tag.pk:
            return

        existing = {translation.language: translation for translation in meta_tag.translations.all()}
        default_language = get_default_language()

        for language in get_content_language_codes():
            values = {
                field: (self.cleaned_data.get(f'{field}_{language}') or '').strip()
                for field in META_TRANSLATION_FIELDS
            }
            translation = existing.get(language)
            if any(values.values()):
                if translation:
                    for field, value in values.items():
                        setattr(translation, field, value)
                    translation.save()
                else:
                    meta_tag.translations.create(language=language, **values)
            elif translation and language != default_language:
                translation.delete()


class BaseMetaTagInline(StackedInline):
    model = MetaTag
    form = MetaTagAdminForm
    extra = 1
    max_num = 1
    can_delete = True

    fieldsets = (
        (
            _('General'),
            {
                'fields': ('is_indexable', 'og_image', 'twitter_card'),
                'classes': ('tab',),
            },
        ),
        *tuple(
            (
                LANGUAGE_LABELS.get(language, language),
                {
                    'fields': _translation_fields(language),
                    'classes': ('tab',),
                },
            )
            for language in get_content_language_codes()
        ),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('translations')

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        for inline_form in formset.forms:
            if not hasattr(inline_form, 'cleaned_data'):
                continue
            if inline_form.cleaned_data.get('DELETE'):
                continue
            instance = inline_form.instance
            if instance.pk and isinstance(inline_form, MetaTagAdminForm):
                inline_form.save_translations(instance)


class ProductMetaTagInline(BaseMetaTagInline):
    fk_name = 'product'


class CategoryMetaTagInline(BaseMetaTagInline):
    fk_name = 'category'


class CollectionMetaTagInline(BaseMetaTagInline):
    fk_name = 'collection'


class PostMetaTagInline(BaseMetaTagInline):
    fk_name = 'post'
