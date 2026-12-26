from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import OpenApiParameter

from .api import ContentLanguageMixin
from .languages import get_content_language_codes, get_default_language


class ContentLanguageAutoSchema(AutoSchema):
    """Inject the `lang` query parameter for views that resolve localized content."""

    def get_override_parameters(self):
        parameters = super().get_override_parameters()
        if not isinstance(self.view, ContentLanguageMixin):
            return parameters
        if any(
            isinstance(parameter, OpenApiParameter)
            and parameter.name == 'lang'
            and parameter.location == OpenApiParameter.QUERY
            for parameter in parameters
        ):
            return parameters

        default = get_default_language()
        codes = get_content_language_codes()
        return [
            *parameters,
            OpenApiParameter(
                name='lang',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                enum=codes,
                default=default,
                description=(
                    'Content language used to resolve localized text fields. '
                    f'Defaults to `{default}` when omitted. Allowed values: {", ".join(codes)}. '
                    'An unsupported value returns HTTP 400. Localized content never falls back '
                    'to another language; catalog listings only include items that have a '
                    'translation in the requested language.'
                ),
            ),
        ]
