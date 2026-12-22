from .languages import get_request_language


class ContentLanguageMixin:
    def get_content_language(self) -> str:
        return get_request_language(getattr(self, 'request', None))

    def get_serializer_context(self) -> dict:
        parent = super()
        if hasattr(parent, 'get_serializer_context'):
            context = parent.get_serializer_context()
        else:
            context = {'request': getattr(self, 'request', None)}
        context.setdefault('content_language', self.get_content_language())
        return context
