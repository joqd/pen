from django.conf import settings
from rest_framework.exceptions import ValidationError


def get_default_language() -> str:
    return settings.DEFAULT_CONTENT_LANGUAGE


def get_content_language_codes() -> list[str]:
    return [code for code, _ in settings.CONTENT_LANGUAGES]


def get_language_label(language: str) -> str:
    return dict(settings.CONTENT_LANGUAGES).get(language, language)


def get_language_fallback_order(language=None) -> list[str]:
    order = []
    for code in (language or get_default_language(), get_default_language(), *get_content_language_codes()):
        if code and code not in order:
            order.append(code)
    return order


def get_request_language(request) -> str:
    language = request.query_params.get('lang') or request.GET.get('lang') if request else None
    if not language:
        return get_default_language()
    if language not in get_content_language_codes():
        allowed = ', '.join(get_content_language_codes())
        raise ValidationError({'lang': f'Unsupported language. Allowed values: {allowed}.'})
    return language


def get_context_language(context) -> str:
    language = context.get('content_language') if context else None
    if language in get_content_language_codes():
        return language
    return get_default_language()
