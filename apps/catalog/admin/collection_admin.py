from django.contrib.admin import display
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin

from apps.seo.admin import CollectionMetaTagInline

from ..models import Collection
from .translation_form import TranslatableContentForm, translation_fields


class CollectionAdminForm(TranslatableContentForm):
    class Meta:
        model = Collection
        fields = ['slug', 'parent', 'image', 'image_dark', 'is_active']


# Intentionally not registered in the admin panel (hidden from admin UI).
class CollectionAdmin(ModelAdmin):
    form = CollectionAdminForm
    inlines = [CollectionMetaTagInline]
    search_fields = ['translations__title', 'translations__short_description', 'slug']
    list_display = ['thumbnail', 'title', 'slug', 'is_active', 'created_at']
    fieldsets = (
        (
            _('General'),
            {
                'classes': ('tab',),
                'fields': ('slug', 'parent', 'image', 'image_dark', 'is_active'),
            },
        ),
        (
            'فارسی',
            {
                'classes': ('tab',),
                'fields': translation_fields('fa'),
            },
        ),
        (
            'انگلیسی',
            {
                'classes': ('tab',),
                'fields': translation_fields('en'),
            },
        ),
        (
            'روسی',
            {
                'classes': ('tab',),
                'fields': translation_fields('ru'),
            },
        ),
        (
            'عربی',
            {
                'classes': ('tab',),
                'fields': translation_fields('ar'),
            },
        ),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('translations')

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if isinstance(form, TranslatableContentForm):
            form.save_translations(obj)

    @display(description=_('Image'))
    def thumbnail(self, obj):
        if not obj.pk or not obj.image:
            return '—'

        return format_html(
            '<img src="{}" style="width:54px;height:54px;object-fit:cover;border-radius:10px;" />',
            obj.image.url,
        )
