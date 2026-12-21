from django.db.models import OuterRef, Subquery, Value
from django.db.models.functions import Coalesce, NullIf

from apps.core.languages import get_default_language


def annotate_localized_text(queryset, translation_model, foreign_key, field, alias, language):
    requested = translation_model.objects.filter(**{foreign_key: OuterRef('pk'), 'language': language}).values(field)[
        :1
    ]
    default = translation_model.objects.filter(
        **{foreign_key: OuterRef('pk'), 'language': get_default_language()}
    ).values(field)[:1]
    expression = Coalesce(
        NullIf(Subquery(requested), Value('')),
        NullIf(Subquery(default), Value('')),
        Value(''),
    )
    return queryset.annotate(**{alias: expression})
