from rest_framework import serializers

from apps.blog.models import Post

from ..models import Product, Review, ReviewStatus


class ReviewUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    phone = serializers.CharField()

    class Meta:
        ref_name = 'ReviewUser'


class ReviewProductSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    title = serializers.SerializerMethodField()
    slug = serializers.SlugField(read_only=True)

    def get_title(self, obj) -> str:
        return obj.localized('title', self.context.get('content_language'))


class ReviewPostSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    title = serializers.CharField(read_only=True)
    slug = serializers.SlugField(read_only=True)


class ReviewReadSerializer(serializers.ModelSerializer):
    user = ReviewUserSerializer(read_only=True)
    product = ReviewProductSerializer(read_only=True, allow_null=True)
    post = ReviewPostSerializer(read_only=True, allow_null=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Review
        fields = (
            'id',
            'user',
            'product',
            'post',
            'rating',
            'comment',
            'status',
            'status_display',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields


class ReviewPaginationSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ReviewReadSerializer(many=True)


class ReviewWriteSerializer(serializers.ModelSerializer):
    product = serializers.SlugRelatedField(
        slug_field='slug',
        queryset=Product.objects.all(),
        required=False,
        allow_null=True,
        help_text='Product slug. Provide exactly one of `product` or `post`.',
    )
    post = serializers.SlugRelatedField(
        slug_field='slug',
        queryset=Post.objects.all(),
        required=False,
        allow_null=True,
        help_text='Published post slug with comments enabled. Provide exactly one of `product` or `post`.',
    )

    class Meta:
        model = Review
        fields = ('id', 'product', 'post', 'rating', 'comment')
        read_only_fields = ('id',)

    def validate_post(self, post):
        if post is None:
            return post
        if not post.is_published:
            raise serializers.ValidationError('Only published posts can be reviewed.')
        if not post.allow_comments:
            raise serializers.ValidationError('Comments are disabled for this post.')
        return post

    def validate(self, attrs):
        product = attrs['product'] if 'product' in attrs else getattr(self.instance, 'product', None)
        post = attrs['post'] if 'post' in attrs else getattr(self.instance, 'post', None)

        if (product is None) == (post is None):
            raise serializers.ValidationError('Provide exactly one of product or post.')

        qs = Review.objects.filter(user=self.context['request'].user)
        if product is not None:
            qs = qs.filter(product=product)
        else:
            qs = qs.filter(post=post)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            target = 'product' if product is not None else 'post'
            raise serializers.ValidationError({target: f'You have already reviewed this {target}.'})

        return attrs

    def create(self, validated_data):
        request = self.context['request']
        validated_data['user'] = request.user
        validated_data['status'] = ReviewStatus.PENDING
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data['status'] = ReviewStatus.PENDING
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        return ReviewReadSerializer(instance, context=self.context).data
