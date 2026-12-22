from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

User = get_user_model()


def full_name_field():
    return serializers.CharField(
        max_length=150,
        min_length=2,
        required=False,
        allow_blank=True,
        error_messages={'min_length': _('name must be at least 2 characters.')},
    )


class LoginSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=14)


class LoginResponseSerializer(serializers.Serializer):
    detail = serializers.CharField(read_only=True)
    code = serializers.CharField(max_length=6, read_only=True, required=False)


class UserResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'phone', 'full_name', 'avatar']


class VerifyOTPSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=14)
    code = serializers.CharField(max_length=6)
    full_name = full_name_field()


class VerifyOTPResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    phone = serializers.CharField(max_length=14)
    full_name = serializers.CharField(max_length=150, allow_blank=True)


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            'full_name',
            'avatar',
        ]

    def validate_full_name(self, value):
        value = value.strip()

        if len(value) < 2:
            raise serializers.ValidationError(_('name must be at least 2 characters.'))

        return value
