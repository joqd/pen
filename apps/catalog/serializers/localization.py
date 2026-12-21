from apps.core.languages import get_context_language


class LocalizedContentSerializerMixin:
    def get_content_language(self) -> str:
        return get_context_language(self.context)

    def localized(self, instance, field: str) -> str:
        return instance.localized(field, self.get_content_language())
