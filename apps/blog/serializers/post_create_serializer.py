from django.db import transaction
from rest_framework import serializers

from apps.catalog.models import Category, Collection

from ..models.post_model import Post, PostMedia
from apps.catalog.serializers.product_create_serializer import Base64ImageField


class PostMediaCreateSerializer(serializers.ModelSerializer):
    file = Base64ImageField()
    alt_text = serializers.CharField(max_length=255, required=False, allow_blank=True)

    class Meta:
        model = PostMedia
        fields = ['id', 'file', 'alt_text']
        read_only_fields = ['id']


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
        if Post.objects.filter(slug=value).exists():
            raise serializers.ValidationError('A post with this slug already exists.')
        return value

    @transaction.atomic
    def create(self, validated_data):
        media_data = validated_data.pop('media', [])
        collections = validated_data.pop('collections', [])

        post = Post.objects.create(**validated_data)

        if collections:
            post.collections.set(collections)

        for media_item in media_data:
            PostMedia.objects.create(post=post, **media_item)

        return post
