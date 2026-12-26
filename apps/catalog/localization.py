from django.db.models import Exists, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce, NullIf

from apps.core.languages import get_default_language


def annotate_localized_text(queryset, translation_model, foreign_key, field, alias, language):
    language = language or get_default_language()
    translation = translation_model.objects.filter(
        **{foreign_key: OuterRef('pk'), 'language': language}
    ).values(field)[:1]
    expression = Coalesce(NullIf(Subquery(translation), Value('')), Value(''))
    return queryset.annotate(**{alias: expression})


def filter_translated_content(queryset, translation_model, foreign_key, language):
    language = language or get_default_language()
    translations = translation_model.objects.filter(
        **{foreign_key: OuterRef('pk'), 'language': language}
    ).exclude(title='')
    return queryset.filter(Exists(translations))
