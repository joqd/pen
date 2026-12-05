import base64
import uuid

import requests
from django.core.cache import cache
from django.utils.translation import gettext_lazy as _

from .base import BaseGatewayAdapter, GatewayAdapterError, PaymentRequestResult, PaymentVerifyResult


class TorobPayError(GatewayAdapterError):
    def __init__(self, message, *, http_status=None, code=None, user_message=''):
        super().__init__(message)
        self.http_status = http_status
        self.code = code
        self.user_message = user_message


class TorobPayAdapter(BaseGatewayAdapter):
    BASE_URL = 'https://cpg.torobpay.com'
    TOKEN_URL = f'{BASE_URL}/api/online/v1/oauth/token'
    ELIGIBLE_URL = f'{BASE_URL}/api/online/offer/v1/eligible'
    PAYMENT_TOKEN_URL = f'{BASE_URL}/api/online/payment/v1/token'
    STATUS_URL = f'{BASE_URL}/api/online/payment/v1/status'
    VERIFY_URL = f'{BASE_URL}/api/online/payment/v1/verify'
    SETTLE_URL = f'{BASE_URL}/api/online/payment/v1/settle'
    REVERT_URL = f'{BASE_URL}/api/online/payment/v1/revert'
    CANCEL_URL = f'{BASE_URL}/api/online/payment/v1/cancel'

    REQUEST_TIMEOUT = 15
    JWT_CACHE_TIMEOUT = 50 * 60
    JWT_CACHE_PREFIX = 'torobpay:jwt:'

    MIN_AMOUNT = 200_000
    MAX_AMOUNT = 1_000_000_000
    PAYMENT_METHOD_TYPE = 'ONLINE_CREDIT'
    CALLBACK_OK_STATE = 'OK'
    DEFAULT_CATEGORY = 'general'
    DEFAULT_ITEM_NAME = 'Order'
    MAX_ITEM_NAME_LENGTH = 255

    ERROR_MESSAGES = {
        1000: _('Authentication or amount data is missing.'),
        1003: _('The submitted data is invalid.'),
        1005: _('The payment token is invalid.'),
        1007: _('No order was found for this token.'),
        1016: _('Orders with a discount code cannot be modified.'),
        1023: _('Username or password is missing.'),
        1048: _('This token does not belong to this merchant.'),
        1053: _('The order state does not allow this operation.'),
        1065: _('More than 30 minutes have passed since the payment.'),
        1099: _('The merchant account is inactive.'),
    }
    DEFAULT_ERROR_MESSAGE = _('Unknown error returned by TorobPay.')
    AMOUNT_MISMATCH_MESSAGE = _('The paid amount does not match the transaction amount.')
    VERIFY_FAILED_MESSAGE = _('The payment could not be verified.')

    def _cred(self, key):
        value = self.gateway.credentials.get(key)
        if not value:
            raise GatewayAdapterError(f'Gateway "{self.gateway}" has no {key} configured.')
        return value

    def _basic_auth_header(self):
        raw = f'{self._cred("client_id")}:{self._cred("client_secret")}'.encode()
        return f'Basic {base64.b64encode(raw).decode()}'

    def _token_cache_key(self):
        return f'{self.JWT_CACHE_PREFIX}{self._cred("client_id")}'

    def _get_access_token(self, *, force_refresh=False):
        cache_key = self._token_cache_key()
        if not force_refresh:
            token = cache.get(cache_key)
            if token:
                return token

        body = self._request(
            'POST',
            self.TOKEN_URL,
            headers={'Authorization': self._basic_auth_header()},
            json_body={'username': self._cred('username'), 'password': self._cred('password')},
        )
        token = body.get('access_token')
        if not token:
            raise TorobPayError(f'TorobPay token response has no access_token: {body}')

        cache.set(cache_key, token, self.JWT_CACHE_TIMEOUT)
        return token

    def _request(self, method, url, *, headers=None, json_body=None, params=None):
        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                json=json_body,
                params=params,
                timeout=self.REQUEST_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise TorobPayError(f'TorobPay request to {url} failed: {exc}') from exc

        try:
            body = response.json()
        except ValueError as exc:
            raise TorobPayError(
                f'TorobPay returned a non-JSON response from {url} '
                f'(http_status={response.status_code}): {response.text[:200]!r}',
                http_status=response.status_code,
            ) from exc

        if response.status_code >= 400 or body.get('successful') is False:
            error = body.get('error') or {}
            code = error.get('code')
            raise TorobPayError(
                f'TorobPay call to {url} failed (http_status={response.status_code}, '
                f'code={code}, message={error.get("message")})',
                http_status=response.status_code,
                code=code,
                user_message=(
                    self.ERROR_MESSAGES.get(code)
                    or error.get('user_message')
                    or error.get('message_user')
                    or self.DEFAULT_ERROR_MESSAGE
                ),
            )

        return body.get('response', body)

    def _authed_request(self, method, url, *, json_body=None, params=None):
        for attempt in (1, 2):
            token = self._get_access_token(force_refresh=attempt == 2)
            try:
                return self._request(
                    method,
                    url,
                    headers={'Authorization': f'Bearer {token}'},
                    json_body=json_body,
                    params=params,
                )
            except TorobPayError as exc:
                if exc.http_status != 401 or attempt == 2:
                    raise

    def is_eligible(self, *, amount):
        if not self.MIN_AMOUNT <= amount <= self.MAX_AMOUNT:
            return False
        data = self._authed_request('GET', self.ELIGIBLE_URL, params={'amount': amount})
        return bool(data.get('eligible'))

    def request_payment(
        self,
        *,
        amount,
        callback_url,
        description,
        mobile='',
        email='',
        order_id='',
        address='',
        postal_code='',
        customer_name='',
        city='',
        province='',
        phone_registration='',
    ):
        if not self.MIN_AMOUNT <= amount <= self.MAX_AMOUNT:
            raise GatewayAdapterError(
                f'TorobPay amount must be between {self.MIN_AMOUNT} and {self.MAX_AMOUNT} Rials, got {amount}.'
            )

        required = {
            'address': address,
            'postal_code': postal_code,
            'customer_name': customer_name,
            'city': city,
            'province': province,
            'phone_registration': phone_registration or mobile,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise GatewayAdapterError(f'TorobPay requires checkout fields: {", ".join(missing)}')

        transaction_id = order_id or uuid.uuid4().hex
        cart_item = {
            'id': transaction_id,
            'name': (description or self.DEFAULT_ITEM_NAME)[: self.MAX_ITEM_NAME_LENGTH],
            'count': 1,
            'amount': amount,
            'category': self.DEFAULT_CATEGORY,
            'commissionType': 0,
        }

        payload = {
            'amount': amount,
            'paymentMethodTypeDto': self.PAYMENT_METHOD_TYPE,
            'returnURL': callback_url,
            'transactionId': transaction_id,
            'cartList': [
                {
                    'cartId': transaction_id,
                    'totalAmount': amount,
                    'taxAmount': 0,
                    'shippingAmount': 0,
                    'isTaxIncluded': False,
                    'isShipmentIncluded': False,
                    'cartItems': [cart_item],
                }
            ],
            'address': address,
            'postalCode': postal_code,
            'name_full_customer': customer_name,
            'city': city,
            'province': province,
            'number_phone_registration': phone_registration or mobile,
        }
        if mobile:
            payload['mobile'] = mobile

        data = self._authed_request('POST', self.PAYMENT_TOKEN_URL, json_body=payload)

        if not data.get('paymentToken') or not data.get('paymentPageUrl'):
            raise GatewayAdapterError(f'TorobPay response is missing paymentToken/paymentPageUrl: {data}')

        return PaymentRequestResult(
            authority=transaction_id,
            redirect_url=data['paymentPageUrl'],
            raw_response=data,
        )

    @classmethod
    def extract_callback_params(cls, request):
        data = getattr(request, 'data', None) or request.POST
        transaction_id = data.get('transactionId', '')
        status = 'OK' if data.get('state') == cls.CALLBACK_OK_STATE else 'NOK'
        return transaction_id, status

    def verify_payment(self, *, authority, amount, payment_token=''):
        if not payment_token:
            raise GatewayAdapterError('TorobPay verify_payment() requires payment_token.')

        try:
            status = self.inquire_payment(payment_token=payment_token)
            paid_amount = status.get('amount')
            if paid_amount is not None and int(paid_amount) != int(amount):
                return PaymentVerifyResult(
                    success=False,
                    raw_response=status,
                    error_code='amount_mismatch',
                    error_message=str(self.AMOUNT_MISMATCH_MESSAGE),
                )

            data = self._authed_request('POST', self.VERIFY_URL, json_body={'paymentToken': payment_token})
        except TorobPayError as exc:
            return PaymentVerifyResult(
                success=False,
                raw_response={'error': str(exc)},
                error_code=str(exc.code or ''),
                error_message=str(exc.user_message or self.VERIFY_FAILED_MESSAGE),
            )

        return PaymentVerifyResult(
            success=True,
            ref_id=str(data.get('transactionId', authority)),
            raw_response=data,
        )

    def inquire_payment(self, *, payment_token):
        return self._authed_request('GET', self.STATUS_URL, params={'paymentToken': payment_token})

    def settle_payment(self, *, payment_token):
        return self._authed_request('POST', self.SETTLE_URL, json_body={'paymentToken': payment_token})

    def revert_payment(self, *, payment_token):
        return self._authed_request('POST', self.REVERT_URL, json_body={'paymentToken': payment_token})

    def cancel_payment(self, *, payment_token):
        return self._authed_request('POST', self.CANCEL_URL, json_body={'paymentToken': payment_token})
