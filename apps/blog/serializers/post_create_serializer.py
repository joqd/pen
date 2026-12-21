import re

from django.db import transaction
from rest_framework import serializers

from apps.catalog.models import Category, Collection
from apps.catalog.serializers.product_create_serializer import Base64ImageField

from ..models.post_model import Post, PostMedia

MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB

# `![alt](media:0)` in content -> replaced with the URL of the first uploaded media item.
MEDIA_REF = re.compile(r'\(media:(\d+)\)')


def validate_image_size(file):
    if file and file.size > MAX_IMAGE_SIZE:
        raise serializers.ValidationError(f'Image is too large (max {MAX_IMAGE_SIZE // (1024 * 1024)} MB).')
    return file


class PostMediaCreateSerializer(serializers.ModelSerializer):
    file = Base64ImageField()
    alt_text = serializers.CharField(max_length=255, required=False, allow_blank=True)

    class Meta:
        model = PostMedia
        fields = ['id', 'file', 'alt_text', 'uploaded_at']
        read_only_fields = ['id', 'uploaded_at']

    def validate_file(self, value):
        return validate_image_size(value)


class PostCreateSerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(max_length=280, required=False, allow_unicode=True)
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all(), required=False, allow_null=True)
    collections = serializers.PrimaryKeyRelatedField(queryset=Collection.objects.all(), many=True, required=False)
    featured_image = Base64ImageField(required=False, allow_null=True)
    media = PostMediaCreateSerializer(many=True, required=False)

    class Meta:
        model = Post
        fields = [
            'id',
            'title',
            'slug',
            'language',
            'excerpt',
            'content',
            'content_html',
            'category',
            'collections',
            'status',
            'featured',
            'featured_image',
            'allow_comments',
            'published_at',
            'media',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'content_html', 'created_at', 'updated_at']

    def validate_slug(self, value):
        qs = Post.objects.filter(slug=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('A post with this slug already exists.')
        return value

    def validate_featured_image(self, value):
        return validate_image_size(value)

    @staticmethod
    def _resolve_media_refs(post, new_media):
        """Replace (media:N) placeholders in content with real URLs, then re-save to re-render HTML."""

        def repl(match):
            idx = int(match.group(1))
            return f'({new_media[idx].file.url})' if idx < len(new_media) else match.group(0)

        resolved = MEDIA_REF.sub(repl, post.content)
        if resolved != post.content:
            post.content = resolved
            post.save()

    def _add_media(self, post, media_data):
        new_media = [PostMedia.objects.create(post=post, **item) for item in media_data]
        if new_media:
            self._resolve_media_refs(post, new_media)

    @transaction.atomic
    def create(self, validated_data):
        media_data = validated_data.pop('media', [])
        collections = validated_data.pop('collections', [])

        post = Post.objects.create(**validated_data)
        if collections:
            post.collections.set(collections)
        self._add_media(post, media_data)
        return post

    @transaction.atomic
    def update(self, instance, validated_data):
        media_data = validated_data.pop('media', [])  # appended, never replaces existing media
        collections = validated_data.pop('collections', None)

        instance = super().update(instance, validated_data)
        if collections is not None:
            instance.collections.set(collections)
        self._add_media(instance, media_data)
        return instance
