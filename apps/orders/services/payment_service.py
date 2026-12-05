import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.orders.models import Gateway, Order, PaymentTransaction
from apps.orders.services.checkout_service import finalize_paid_order
from apps.payments.adapters.base import GatewayAdapterError
from apps.payments.adapters.registery import get_adapter

logger = logging.getLogger(__name__)

PENDING_TRANSACTION_TIMEOUT_MINUTES = getattr(settings, 'PENDING_TRANSACTION_TIMEOUT_MINUTES', 20)
TOMAN_TO_RIAL = 10


class PaymentCreationError(Exception):
    pass


def _is_torobpay(gateway):
    return gateway.origin == Gateway.Origin.TOROBPAY


def _payment_token(payment_transaction):
    return (payment_transaction.raw_response or {}).get('paymentToken', '')


def _merge_raw_response(payment_transaction, key, data):
    raw = dict(payment_transaction.raw_response or {})
    raw[key] = data
    payment_transaction.raw_response = raw


def _request_extra_kwargs(*, order, gateway, transaction_id):
    if not _is_torobpay(gateway):
        return {}

    address = order.address
    phone = getattr(order.user, 'phone', '') or address.phone

    return {
        'order_id': transaction_id,
        'address': address.address_line,
        'postal_code': address.postal_code,
        'customer_name': address.recipient_name,
        'city': address.city.name,
        'province': address.province.name,
        'phone_registration': phone,
    }


def _verify_extra_kwargs(payment_transaction):
    if not _is_torobpay(payment_transaction.gateway):
        return {}
    return {'payment_token': _payment_token(payment_transaction)}


def _revert_if_supported(payment_transaction):
    if not _is_torobpay(payment_transaction.gateway):
        return

    adapter = get_adapter(payment_transaction.gateway)
    try:
        response = adapter.revert_payment(payment_token=_payment_token(payment_transaction))
    except GatewayAdapterError as exc:
        logger.warning('TorobPay revert failed for transaction %s: %s', payment_transaction.pk, exc)
        _merge_raw_response(payment_transaction, 'revert_error', str(exc))
        return

    _merge_raw_response(payment_transaction, 'revert', response)


def is_gateway_available_for_order(*, order, gateway):
    adapter = get_adapter(gateway)
    if not hasattr(adapter, 'is_eligible'):
        return True

    try:
        return adapter.is_eligible(amount=order.total_amount * TOMAN_TO_RIAL)
    except GatewayAdapterError as exc:
        logger.warning('Eligibility check failed for gateway %s: %s', gateway.origin, exc)
        return False


def create_payment_transaction(*, order, gateway, request):
    with transaction.atomic():
        order = (
            Order.objects.select_for_update()
            .select_related('user', 'address__city', 'address__province')
            .get(pk=order.pk)
        )

        if not order.is_payable:
            raise PaymentCreationError(_('This order is no longer payable.'))

        order.transactions.filter(status=PaymentTransaction.Status.PENDING).update(
            status=PaymentTransaction.Status.CANCELED,
            updated_at=timezone.now(),
        )

        payment_transaction = PaymentTransaction.objects.create(
            order=order,
            gateway=gateway,
            amount=order.total_amount,
            expires_at=timezone.now() + timedelta(minutes=PENDING_TRANSACTION_TIMEOUT_MINUTES),
        )

    transaction_id = f'{order.order_number}-{payment_transaction.pk}'
    callback_url = request.build_absolute_uri(f'/api/payments/callback/{gateway.origin}/')
    mobile = getattr(order.user, 'phone', '') or ''
    adapter = get_adapter(gateway)

    try:
        result = adapter.request_payment(
            amount=payment_transaction.amount * TOMAN_TO_RIAL,
            callback_url=callback_url,
            description=f'Payment for order {order.order_number}',
            mobile=mobile,
            **_request_extra_kwargs(order=order, gateway=gateway, transaction_id=transaction_id),
        )
    except GatewayAdapterError as exc:
        PaymentTransaction.objects.filter(pk=payment_transaction.pk).update(
            status=PaymentTransaction.Status.FAILED,
            raw_response={'error': str(exc)},
            updated_at=timezone.now(),
        )
        logger.warning('Payment request failed for order %s: %s', order.order_number, exc)
        raise PaymentCreationError(_('Could not reach the payment gateway. Please try again.')) from exc

    payment_transaction.authority = result.authority
    payment_transaction.raw_response = result.raw_response
    payment_transaction.save(update_fields=['authority', 'raw_response', 'updated_at'])

    return payment_transaction, result.redirect_url


@transaction.atomic
def handle_payment_callback(*, gateway_origin, authority, gateway_status):
    try:
        payment_transaction = (
            PaymentTransaction.objects.select_for_update()
            .select_related('order', 'gateway')
            .get(authority=authority, gateway__origin=gateway_origin)
        )
    except PaymentTransaction.DoesNotExist as exc:
        raise PaymentCreationError(_('No matching transaction was found.')) from exc

    if payment_transaction.status != PaymentTransaction.Status.PENDING:
        return payment_transaction

    if gateway_status != 'OK':
        payment_transaction.status = PaymentTransaction.Status.FAILED
        payment_transaction.save(update_fields=['status', 'updated_at'])
        return payment_transaction

    adapter = get_adapter(payment_transaction.gateway)

    try:
        result = adapter.verify_payment(
            authority=authority,
            amount=payment_transaction.amount * TOMAN_TO_RIAL,
            **_verify_extra_kwargs(payment_transaction),
        )
    except GatewayAdapterError as exc:
        payment_transaction.status = PaymentTransaction.Status.FAILED
        _merge_raw_response(payment_transaction, 'error', str(exc))
        _revert_if_supported(payment_transaction)
        payment_transaction.save(update_fields=['status', 'raw_response', 'updated_at'])
        logger.warning('Payment verify failed for transaction %s: %s', payment_transaction.pk, exc)
        return payment_transaction

    payment_transaction.verified_at = timezone.now()
    _merge_raw_response(payment_transaction, 'verify', result.raw_response)

    if not result.success:
        logger.warning(
            'Payment verify rejected for transaction %s: code=%s message=%s',
            payment_transaction.pk,
            result.error_code,
            result.error_message,
        )
        payment_transaction.status = PaymentTransaction.Status.FAILED
        _revert_if_supported(payment_transaction)
        payment_transaction.save(update_fields=['status', 'raw_response', 'verified_at', 'updated_at'])
        return payment_transaction

    payment_transaction.status = PaymentTransaction.Status.SUCCESS
    payment_transaction.ref_id = result.ref_id
    payment_transaction.save(update_fields=['status', 'ref_id', 'raw_response', 'verified_at', 'updated_at'])

    order = Order.objects.select_for_update().get(pk=payment_transaction.order_id)
    finalize_paid_order(order)
    order.status = Order.Status.PAID
    order.paid_at = timezone.now()
    order.save(update_fields=['status', 'paid_at', 'updated_at'])

    return payment_transaction


def settle_payment_transaction(payment_transaction):
    if not _is_torobpay(payment_transaction.gateway):
        return payment_transaction

    adapter = get_adapter(payment_transaction.gateway)
    response = adapter.settle_payment(payment_token=_payment_token(payment_transaction))
    _merge_raw_response(payment_transaction, 'settle', response)
    payment_transaction.save(update_fields=['raw_response', 'updated_at'])
    return payment_transaction
