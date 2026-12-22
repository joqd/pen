from django.conf import settings
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.serializers.torob_serializer import TorobRequestSerializer, TorobResponseSerializer
from apps.catalog.torob.auth import TorobTokenError, verify_torob_token
from apps.catalog.torob.feed import TorobRequestError, build_payload, media_base_from_request, parse_request_body


@extend_schema(
    tags=['Torob'],
    request=TorobRequestSerializer,
    responses={
        200: TorobResponseSerializer,
        400: OpenApiResponse(description='Invalid or empty request body.'),
        403: OpenApiResponse(description='Missing or invalid X-Torob-Token header.'),
    },
)
class TorobProductsView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]

    def post(self, request):
        token = request.headers.get('X-Torob-Token', '')
        if not token:
            return Response({'error': 'X-Torob-Token header is missing'}, status=status.HTTP_403_FORBIDDEN)

        if not settings.DEBUG:
            try:
                verify_torob_token(token, expected_audience=request.get_host())
            except TorobTokenError:
                return Response({'error': 'X-Torob-Token is invalid'}, status=status.HTTP_403_FORBIDDEN)

        try:
            body = request.data
        except APIException:
            return Response({'error': 'Request body must be valid JSON'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            params = parse_request_body(body)
        except TorobRequestError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(build_payload(params, media_base_from_request(request)), status=status.HTTP_200_OK)
