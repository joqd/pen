from rest_framework import filters


class AliasingOrderingFilter(filters.OrderingFilter):
    """
    Extends DRF's `OrderingFilter` with two things the plain version can't do:

    1. Public param aliases. Plain `OrderingFilter` only ever accepts
       `?ordering=<queryset_field>`. The (field, label) tuple form of
       `ordering_fields` does NOT rename the query parameter — the first
       element is always the real field name that must appear in the URL;
       the second is just a display label for the browsable API. So
       `ordering_fields = [('min_price', 'price')]` still requires
       `?ordering=min_price`, never `?ordering=price`. Here, each requested
       term is looked up in `view.ordering_param_aliases` (public name ->
       real field/annotation name) and rewritten *before* DRF's normal
       validation runs, so callers can use a friendly name (`price`) for an
       internal annotation (`min_price`).

    2. Deterministic, "grouped" ordering that's stable across pages.
       - `view.ordering_priority_fields`: fields prepended to *every*
         ordering, regardless of what the client requested or the default.
         We use this to always push products with no in-stock active variant
         to the very end of the list, no matter which field/direction is
         used to sort the rest.
       - A trailing `-id` tie-breaker is appended automatically if the
         resolved ordering doesn't already end on `id`. Without a fully
         deterministic ORDER BY, rows that tie on the requested field(s)
         can come back in a different relative order on different pages
         (or even on repeated requests for the same page), which would let
         a "no variant" product leak onto an earlier page or a "has
         variant" product get skipped/duplicated across pages.
    """

    def get_ordering(self, request, queryset, view):
        ordering_param = request.query_params.get(self.ordering_param)
        aliases = getattr(view, 'ordering_param_aliases', {})

        if ordering_param:
            requested = [term.strip() for term in ordering_param.split(',') if term.strip()]
            aliased = [self._apply_alias(term, aliases) for term in requested]
            ordering = self.remove_invalid_fields(queryset, aliased, view, request)
        else:
            ordering = None

        if not ordering:
            ordering = self.get_default_ordering(view) or ()

        return self._finalize(view, list(ordering))

    @staticmethod
    def _apply_alias(term, aliases):
        sign = '-' if term.startswith('-') else ''
        name = term.lstrip('-')
        return sign + aliases.get(name, name)

    @staticmethod
    def _finalize(view, ordering):
        priority = list(getattr(view, 'ordering_priority_fields', ()))
        # Don't let a priority field also appear later in the user-chosen
        # ordering (would be redundant / could conflict on direction).
        priority_names = {field.lstrip('-') for field in priority}
        ordering = [field for field in ordering if field.lstrip('-') not in priority_names]

        combined = priority + ordering
        if not any(field.lstrip('-') == 'id' for field in combined):
            combined.append('-id')
        return combined
