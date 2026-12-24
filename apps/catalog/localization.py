from django.db.models import OuterRef, Subquery, Value
from django.db.models.functions import Coalesce, NullIf

from apps.core.languages import get_language_fallback_order


def annotate_localized_text(queryset, translation_model, foreign_key, field, alias, language):
    expressions = []
    for code in get_language_fallback_order(language):
        translation = translation_model.objects.filter(
            **{foreign_key: OuterRef('pk'), 'language': code}
        ).values(field)[:1]
        expressions.append(NullIf(Subquery(translation), Value('')))
    expression = Coalesce(*expressions, Value(''))
    return queryset.annotate(**{alias: expression})
