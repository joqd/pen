from django import forms
from django.conf import settings
from unfold.widgets import UnfoldAdminTextareaWidget, UnfoldAdminTextInputWidget

from apps.core.languages import get_content_language_codes

TRANSLATION_FIELDS = ('title', 'short_description', 'description')
FIELD_LABELS = {
    'title': 'عنوان',
    'short_description': 'توضیحات کوتاه',
    'description': 'توضیحات',
}


def translation_field_name(field: str, language: str) -> str:
    return f'{field}_{language}'


def translation_fields(language: str) -> tuple[str, ...]:
    return tuple(translation_field_name(field, language) for field in TRANSLATION_FIELDS)


def _field_for(field: str, language: str, label: str):
    if field == 'description':
        return forms.CharField(
            label=label,
            required=False,
            widget=UnfoldAdminTextareaWidget(attrs={'rows': 4}),
        )
    max_length = 320 if field == 'short_description' else 255
    return forms.CharField(
        label=label,
        max_length=max_length,
        required=False,
        widget=UnfoldAdminTextInputWidget(),
    )


class TranslatableContentForm(forms.ModelForm):
    translation_required_fields = {'fa': ('title',)}

    title_fa = _field_for('title', 'fa', 'عنوان (فارسی)')
    short_description_fa = _field_for('short_description', 'fa', 'توضیحات کوتاه (فارسی)')
    description_fa = _field_for('description', 'fa', 'توضیحات (فارسی)')
    title_en = _field_for('title', 'en', 'عنوان (انگلیسی)')
    short_description_en = _field_for('short_description', 'en', 'توضیحات کوتاه (انگلیسی)')
    description_en = _field_for('description', 'en', 'توضیحات (انگلیسی)')
    title_ru = _field_for('title', 'ru', 'عنوان (روسی)')
    short_description_ru = _field_for('short_description', 'ru', 'توضیحات کوتاه (روسی)')
    description_ru = _field_for('description', 'ru', 'توضیحات (روسی)')
    title_ar = _field_for('title', 'ar', 'عنوان (عربی)')
    short_description_ar = _field_for('short_description', 'ar', 'توضیحات کوتاه (عربی)')
    description_ar = _field_for('description', 'ar', 'توضیحات (عربی)')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        languages = [language for language in get_content_language_codes() if f'title_{language}' in self.fields]
        existing = {}
        if self.instance and self.instance.pk:
            existing = {translation.language: translation for translation in self.instance.translations.all()}
        for language in languages:
            translation = existing.get(language)
            for field in TRANSLATION_FIELDS:
                name = translation_field_name(field, language)
                self.fields[name].initial = getattr(translation, field, '') if translation else ''
                self.fields[name].required = field in self.translation_required_fields.get(language, ())

    def save_translations(self, instance):
        default_language = settings.DEFAULT_CONTENT_LANGUAGE
        existing = {translation.language: translation for translation in instance.translations.all()}
        for language in get_content_language_codes():
            if f'title_{language}' not in self.fields:
                continue
            values = {
                field: (self.cleaned_data.get(translation_field_name(field, language)) or '').strip()
                for field in TRANSLATION_FIELDS
            }
            translation = existing.get(language)
            if any(values.values()):
                if translation:
                    for field, value in values.items():
                        setattr(translation, field, value)
                    translation.save()
                else:
                    instance.translations.create(language=language, **values)
            elif translation and language != default_language:
                translation.delete()
