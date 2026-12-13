from datetime import timedelta
from decimal import Decimal
import hashlib
import hmac
import json
import secrets
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .models import (
    Camera,
    Classroom,
    Organization,
    OrganizationSubscription,
    PaymentRecord,
    SubscriptionPlan,
    User,
)


RESOURCE_META = {
    'classrooms': ('max_classrooms', 'classrooms', 'classroom'),
    'cameras': ('max_cameras', 'cameras', 'camera'),
    'teachers': ('max_teachers', 'active teachers', 'teacher'),
}

DEFAULT_PLAN_SPECS = (
    {
        'code': 'starter',
        'name': 'Starter',
        'description': 'Monthly plan for a single college department or small school.',
        'billing_interval': SubscriptionPlan.BillingInterval.MONTHLY,
        'duration_days': 30,
        'price_php': Decimal('2499.00'),
        'max_classrooms': 3,
        'max_cameras': 9,
        'max_teachers': 15,
        'is_active': True,
        'is_public': True,
        'sort_order': 1,
    },
    {
        'code': 'standard',
        'name': 'Standard',
        'description': 'Monthly plan for medium K-12 schools and university colleges.',
        'billing_interval': SubscriptionPlan.BillingInterval.MONTHLY,
        'duration_days': 30,
        'price_php': Decimal('5999.00'),
        'max_classrooms': 10,
        'max_cameras': 30,
        'max_teachers': 50,
        'is_active': True,
        'is_public': True,
        'sort_order': 2,
    },
    {
        'code': 'campus',
        'name': 'Campus',
        'description': 'Monthly multi-building plan for full campus deployments.',
        'billing_interval': SubscriptionPlan.BillingInterval.MONTHLY,
        'duration_days': 30,
        'price_php': Decimal('12999.00'),
        'max_classrooms': 25,
        'max_cameras': 75,
        'max_teachers': 150,
        'is_active': True,
        'is_public': True,
        'sort_order': 3,
    },
)


class StripeError(Exception):
    pass


def ensure_default_plans():
    plans = {}
    for spec in DEFAULT_PLAN_SPECS:
        plan, _ = SubscriptionPlan.objects.get_or_create(
            code=spec['code'],
            defaults=spec,
        )
        plans[spec['code']] = plan
    return plans


def organization_usage(organization_id):
    return {
        'classrooms': Classroom.objects.filter(
            organization_id=organization_id,
            archived_at__isnull=True,
        ).count(),
        'cameras': Camera.objects.filter(
            classroom__organization_id=organization_id,
            classroom__archived_at__isnull=True,
            archived_at__isnull=True,
        ).count(),
        'teachers': User.objects.filter(
            organization_id=organization_id,
            role=User.Role.TEACHER,
            status=User.Status.ACTIVE,
            is_active=True,
        ).count(),
    }


def effective_subscription_status(subscription, now=None):
    now = now or timezone.now()
    if subscription.status == OrganizationSubscription.Status.SUSPENDED:
        return OrganizationSubscription.Status.SUSPENDED
    if now <= subscription.current_period_end:
        if subscription.status == OrganizationSubscription.Status.TRIAL:
            return OrganizationSubscription.Status.TRIAL
        return OrganizationSubscription.Status.ACTIVE
    grace_end = subscription.current_period_end + timedelta(days=subscription.grace_period_days)
    if now <= grace_end:
        return OrganizationSubscription.Status.PAST_DUE
    return OrganizationSubscription.Status.SUSPENDED


def days_remaining(subscription, now=None):
    now = now or timezone.now()
    delta = subscription.current_period_end - now
    seconds = delta.total_seconds()
    if seconds >= 0:
        return max(0, int((seconds + 86399) // 86400))
    return -int((-seconds + 86399) // 86400)


def grace_days_remaining(subscription, now=None):
    now = now or timezone.now()
    if effective_subscription_status(subscription, now) != OrganizationSubscription.Status.PAST_DUE:
        return 0
    grace_end = subscription.current_period_end + timedelta(days=subscription.grace_period_days)
    seconds = max(0.0, (grace_end - now).total_seconds())
    return max(0, int((seconds + 86399) // 86400))


def get_organization_subscription(organization):
    if organization is None:
        return None
    organization_id = organization.pk if isinstance(organization, Organization) else organization
    return (
        OrganizationSubscription.objects.select_related('plan', 'organization')
        .filter(organization_id=organization_id)
        .first()
    )


def ensure_organization_subscription(
    organization,
    *,
    plan=None,
    status=OrganizationSubscription.Status.TRIAL,
    duration_days=None,
    suspended_reason='',
):
    existing = get_organization_subscription(organization)
    if existing is not None:
        return existing
    if plan is None:
        plan = (
            SubscriptionPlan.objects.filter(code='starter', is_active=True).first()
            or SubscriptionPlan.objects.filter(is_active=True).order_by('sort_order', 'price_php', 'pk').first()
        )
        if plan is None:
            plan = ensure_default_plans()['starter']
    now = timezone.now()
    cycle_days = duration_days if duration_days is not None else plan.duration_days
    grace_days = max(0, int(getattr(settings, 'SUBSCRIPTION_DEFAULT_GRACE_DAYS', 5)))
    subscription, _ = OrganizationSubscription.objects.get_or_create(
        organization=organization,
        defaults={
            'plan': plan,
            'status': status,
            'current_period_start': now,
            'current_period_end': now + timedelta(days=max(1, cycle_days)),
            'grace_period_days': grace_days,
            'suspended_reason': suspended_reason,
        },
    )
    return (
        OrganizationSubscription.objects.select_related('plan', 'organization')
        .get(pk=subscription.pk)
    )


def organization_subscription_state(organization):
    if organization is None:
        return {
            'status': None,
            'locked': False,
            'in_grace_period': False,
            'grace_days_remaining': 0,
            'reason': '',
        }
    subscription = get_organization_subscription(organization)
    if subscription is None:
        return {
            'status': None,
            'locked': False,
            'in_grace_period': False,
            'grace_days_remaining': 0,
            'reason': '',
        }
    effective = effective_subscription_status(subscription)
    return {
        'status': effective,
        'locked': effective == OrganizationSubscription.Status.SUSPENDED,
        'in_grace_period': effective == OrganizationSubscription.Status.PAST_DUE,
        'grace_days_remaining': grace_days_remaining(subscription),
        'reason': (
            subscription.suspended_reason
            if effective == OrganizationSubscription.Status.SUSPENDED
            else ''
        ),
    }


def check_organization_quota(organization, resource, *, additional=1):
    if organization is None or additional <= 0:
        return
    subscription = get_organization_subscription(organization)
    if subscription is None:
        return
    effective = effective_subscription_status(subscription)
    if effective == OrganizationSubscription.Status.SUSPENDED:
        raise serializers.ValidationError({
            'detail': (
                'This organization subscription is suspended. '
                'Renew your monthly plan in Billing & Plan before adding or restoring resources.'
            ),
        })
    limit_field, plural_label, singular_label = RESOURCE_META[resource]
    limit = getattr(subscription.plan, limit_field)
    used = organization_usage(subscription.organization_id)[resource]
    if used + additional > limit:
        raise serializers.ValidationError({
            'detail': (
                f'Your {subscription.plan.name} plan allows up to {limit} {plural_label} '
                f'({used} currently in use). Upgrade your monthly plan or archive an existing '
                f'{singular_label} first.'
            ),
        })


def session_subscription_blocker(organization, *, actor_role=None):
    if organization is None:
        return None
    subscription = get_organization_subscription(organization)
    if subscription is None:
        return None
    effective = effective_subscription_status(subscription)
    if effective != OrganizationSubscription.Status.SUSPENDED:
        return None
    if actor_role == User.Role.ORG_ADMIN:
        return (
            'Your organization subscription is suspended. '
            'Renew your monthly plan in Billing & Plan to start new sessions.'
        )
    return (
        'Live monitoring is currently paused for your organization. '
        'Please contact your Organization Administrator.'
    )


def check_organization_can_start_session(organization, *, actor_role=None):
    blocker = session_subscription_blocker(organization, actor_role=actor_role)
    if blocker:
        raise serializers.ValidationError({'detail': blocker})


def generate_invoice_number():
    stamp = timezone.localdate().strftime('%Y%m%d')
    for _ in range(10):
        candidate = f'INV-{stamp}-{secrets.token_hex(3).upper()}'
        if not PaymentRecord.objects.filter(invoice_number=candidate).exists():
            return candidate
    return f'INV-{stamp}-{secrets.token_hex(6).upper()}'


@transaction.atomic
def apply_paid_payment(
    payment_record,
    *,
    approved_by=None,
    provider_payment_id='',
    method=None,
    paid_at=None,
    notes=None,
):
    record = (
        PaymentRecord.objects.select_for_update()
        .select_related('subscription', 'plan', 'organization')
        .get(pk=payment_record.pk)
    )
    if record.status == PaymentRecord.Status.PAID:
        return record, False

    subscription = (
        OrganizationSubscription.objects.select_for_update()
        .select_related('plan')
        .get(pk=record.subscription_id)
    )
    now = paid_at or timezone.now()
    duration = timedelta(days=max(1, record.plan.duration_days))
    same_plan_active = (
        subscription.plan_id == record.plan_id
        and subscription.status != OrganizationSubscription.Status.SUSPENDED
        and subscription.current_period_end > now
    )
    if same_plan_active:
        period_start = subscription.current_period_end
        period_end = subscription.current_period_end + duration
        subscription.current_period_end = period_end
    else:
        period_start = now
        period_end = now + duration
        subscription.plan = record.plan
        subscription.current_period_start = period_start
        subscription.current_period_end = period_end

    subscription.status = OrganizationSubscription.Status.ACTIVE
    subscription.suspended_reason = ''
    subscription.save(update_fields=[
        'plan',
        'status',
        'current_period_start',
        'current_period_end',
        'suspended_reason',
        'updated_at',
    ])

    record.status = PaymentRecord.Status.PAID
    record.paid_at = now
    record.period_start = period_start
    record.period_end = period_end
    if approved_by is not None:
        record.approved_by = approved_by
    if provider_payment_id:
        record.provider_payment_id = provider_payment_id[:120]
    if method:
        record.method = method
    if notes is not None:
        record.notes = notes
    record.save(update_fields=[
        'status',
        'paid_at',
        'period_start',
        'period_end',
        'approved_by',
        'provider_payment_id',
        'method',
        'notes',
        'updated_at',
    ])
    return record, True


def stripe_configured():
    return bool(getattr(settings, 'STRIPE_SECRET_KEY', '').strip())


def stripe_mode():
    key = getattr(settings, 'STRIPE_SECRET_KEY', '').strip()
    if not key:
        return 'unconfigured'
    if key.startswith('sk_live_') or key.startswith('rk_live_'):
        return 'live'
    return 'test'


def stripe_payment_methods():
    allowed = {'card'}
    configured = getattr(settings, 'STRIPE_PAYMENT_METHODS', ['card'])
    cleaned = [item.strip().lower() for item in configured if item.strip().lower() in allowed]
    return cleaned or ['card']


def _stripe_auth_header():
    secret_key = getattr(settings, 'STRIPE_SECRET_KEY', '').strip()
    if not secret_key:
        raise StripeError('Stripe is not configured yet. Set STRIPE_SECRET_KEY in backend/.env.')
    return f'Bearer {secret_key}'


def _stripe_request(method, path, form_params=None):
    base = getattr(settings, 'STRIPE_API_BASE', 'https://api.stripe.com/v1').rstrip('/')
    url = f'{base}/{path.lstrip("/")}'
    body = urlencode(form_params).encode('utf-8') if form_params is not None else None
    headers = {
        'Authorization': _stripe_auth_header(),
        'Accept': 'application/json',
        'User-Agent': 'TAGAD-Billing/1.0',
    }
    if body is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode('utf-8'))
    except HTTPError as error:
        detail = 'Stripe rejected the checkout request.'
        try:
            body_data = json.loads(error.read().decode('utf-8'))
            err = body_data.get('error') or {}
            if isinstance(err, dict) and err.get('message'):
                detail = err['message']
        except Exception:
            pass
        raise StripeError(detail) from error
    except (URLError, TimeoutError, ValueError) as error:
        raise StripeError('Unable to reach Stripe right now. Try again or use Institutional Invoice.') from error


def create_stripe_checkout_session(
    payment_record,
    *,
    success_url,
    cancel_url,
    billing_email='',
):
    amount_centavos = int((payment_record.amount_php * Decimal('100')).quantize(Decimal('1')))
    if amount_centavos < 3000:
        raise StripeError('Stripe checkout requires an amount of at least PHP 30.00.')

    params = [
        ('mode', 'payment'),
        ('success_url', success_url),
        ('cancel_url', cancel_url),
        ('client_reference_id', payment_record.invoice_number),
        ('line_items[0][quantity]', '1'),
        ('line_items[0][price_data][currency]', 'php'),
        ('line_items[0][price_data][unit_amount]', str(amount_centavos)),
        ('line_items[0][price_data][product_data][name]', f'TAGAD {payment_record.plan.name} (Monthly)'),
        (
            'line_items[0][price_data][product_data][description]',
            f'Up to {payment_record.plan.max_classrooms} classrooms, '
            f'{payment_record.plan.max_cameras} cameras, '
            f'{payment_record.plan.max_teachers} teachers ({payment_record.plan.duration_days} days)',
        ),
        ('metadata[invoice_number]', payment_record.invoice_number),
        ('metadata[organization_id]', str(payment_record.organization_id)),
        ('metadata[plan_code]', payment_record.plan.code),
    ]
    if billing_email:
        params.append(('customer_email', billing_email[:120]))

    data = _stripe_request('POST', 'checkout/sessions', params)
    session_id = data.get('id') or ''
    checkout_url = data.get('url') or ''
    if not session_id or not checkout_url:
        raise StripeError('Stripe did not return a checkout URL.')
    return {'session_id': session_id, 'checkout_url': checkout_url}


def retrieve_stripe_checkout_session(session_id):
    return _stripe_request('GET', f'checkout/sessions/{session_id}')


def extract_stripe_payment_outcome(session_data):
    payment_status = (session_data.get('payment_status') or '').lower()
    is_paid = payment_status == 'paid'
    payment_intent = session_data.get('payment_intent')
    if isinstance(payment_intent, dict):
        provider_payment_id = payment_intent.get('id') or ''
    else:
        provider_payment_id = str(payment_intent or '')
    method_types = session_data.get('payment_method_types') or []
    method = (
        PaymentRecord.Method.STRIPE_CARD
        if 'card' in [str(item).lower() for item in method_types]
        else PaymentRecord.Method.STRIPE_CHECKOUT
    )
    return {
        'is_paid': is_paid,
        'status': payment_status or ('paid' if is_paid else 'unpaid'),
        'provider_payment_id': provider_payment_id,
        'method': method,
    }


def verify_stripe_webhook_signature(raw_body, signature_header, *, tolerance_seconds=300):
    secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '').strip()
    if not secret or not signature_header:
        return False
    timestamp = ''
    v1_signatures = []
    for segment in signature_header.split(','):
        if '=' not in segment:
            continue
        key, value = segment.split('=', 1)
        key = key.strip()
        value = value.strip()
        if key == 't':
            timestamp = value
        elif key == 'v1' and value:
            v1_signatures.append(value)
    if not timestamp or not v1_signatures:
        return False
    try:
        ts_int = int(timestamp)
    except ValueError:
        return False
    if tolerance_seconds is not None and abs(int(time.time()) - ts_int) > tolerance_seconds:
        return False
    body_text = raw_body.decode('utf-8') if isinstance(raw_body, bytes) else str(raw_body)
    payload = f'{timestamp}.{body_text}'.encode('utf-8')
    expected = hmac.new(secret.encode('utf-8'), payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, candidate) for candidate in v1_signatures)
