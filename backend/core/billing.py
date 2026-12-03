import base64
from datetime import timedelta
from decimal import Decimal
import hashlib
import hmac
import json
import secrets
from urllib.error import HTTPError, URLError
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
        'code': 'pilot',
        'name': 'Pilot Trial',
        'description': '30-day evaluation tier for live classroom testing and onboarding.',
        'billing_interval': SubscriptionPlan.BillingInterval.MONTHLY,
        'duration_days': 30,
        'price_php': Decimal('0.00'),
        'max_classrooms': 2,
        'max_cameras': 6,
        'max_teachers': 5,
        'is_active': True,
        'is_public': True,
        'sort_order': 1,
    },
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
        'sort_order': 2,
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
        'sort_order': 3,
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
        'sort_order': 4,
    },
)


class PayMongoError(Exception):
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
):
    existing = get_organization_subscription(organization)
    if existing is not None:
        return existing
    if plan is None:
        plan = (
            SubscriptionPlan.objects.filter(code='pilot').first()
            or SubscriptionPlan.objects.filter(is_active=True).order_by('sort_order', 'price_php', 'pk').first()
        )
        if plan is None:
            plan = ensure_default_plans()['pilot']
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
        },
    )
    return (
        OrganizationSubscription.objects.select_related('plan', 'organization')
        .get(pk=subscription.pk)
    )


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


def paymongo_configured():
    return bool(getattr(settings, 'PAYMONGO_SECRET_KEY', '').strip())


def paymongo_mode():
    key = getattr(settings, 'PAYMONGO_SECRET_KEY', '').strip()
    if not key:
        return 'unconfigured'
    if key.startswith('sk_live_'):
        return 'live'
    return 'test'


def paymongo_payment_methods():
    allowed = {'gcash', 'card', 'paymaya', 'qrph'}
    configured = getattr(settings, 'PAYMONGO_PAYMENT_METHODS', ['gcash', 'card'])
    cleaned = [item.strip().lower() for item in configured if item.strip().lower() in allowed]
    return cleaned or ['gcash', 'card']


def _paymongo_auth_header():
    secret_key = getattr(settings, 'PAYMONGO_SECRET_KEY', '').strip()
    if not secret_key:
        raise PayMongoError('PayMongo is not configured yet. Set PAYMONGO_SECRET_KEY in backend/.env.')
    token = base64.b64encode(f'{secret_key}:'.encode('utf-8')).decode('ascii')
    return f'Basic {token}'


def _paymongo_request(method, path, payload=None):
    base = getattr(settings, 'PAYMONGO_API_BASE', 'https://api.paymongo.com/v1').rstrip('/')
    url = f'{base}/{path.lstrip("/")}'
    body = json.dumps(payload).encode('utf-8') if payload is not None else None
    headers = {
        'Authorization': _paymongo_auth_header(),
        'Accept': 'application/json',
        'User-Agent': 'TAGAD-Billing/1.0',
    }
    if body is not None:
        headers['Content-Type'] = 'application/json'
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode('utf-8'))
    except HTTPError as error:
        detail = 'PayMongo rejected the checkout request.'
        try:
            body_data = json.loads(error.read().decode('utf-8'))
            errors = body_data.get('errors') or []
            if errors and isinstance(errors[0], dict) and errors[0].get('detail'):
                detail = errors[0]['detail']
        except Exception:
            pass
        raise PayMongoError(detail) from error
    except (URLError, TimeoutError, ValueError) as error:
        raise PayMongoError('Unable to reach PayMongo right now. Try again or use Institutional Invoice.') from error


def create_paymongo_checkout_session(
    payment_record,
    *,
    success_url,
    cancel_url,
    billing_email='',
    billing_name='',
):
    amount_centavos = int((payment_record.amount_php * Decimal('100')).quantize(Decimal('1')))
    if amount_centavos < 2000:
        raise PayMongoError('PayMongo checkout requires an amount of at least PHP 20.00.')
    attributes = {
        'send_email_receipt': False,
        'show_description': True,
        'show_line_items': True,
        'description': (
            f'TAGAD {payment_record.plan.name} Monthly Subscription '
            f'({payment_record.organization.organization_name})'
        ),
        'line_items': [
            {
                'currency': 'PHP',
                'amount': amount_centavos,
                'name': f'TAGAD {payment_record.plan.name} (Monthly)',
                'quantity': 1,
                'description': (
                    f'Up to {payment_record.plan.max_classrooms} classrooms, '
                    f'{payment_record.plan.max_cameras} cameras, '
                    f'{payment_record.plan.max_teachers} teachers ({payment_record.plan.duration_days} days)'
                ),
            },
        ],
        'payment_method_types': paymongo_payment_methods(),
        'reference_number': payment_record.invoice_number,
        'success_url': success_url,
        'cancel_url': cancel_url,
    }
    billing = {}
    if billing_name:
        billing['name'] = billing_name[:120]
    if billing_email:
        billing['email'] = billing_email[:120]
    if billing:
        attributes['billing'] = billing

    data = _paymongo_request('POST', 'checkout_sessions', {'data': {'attributes': attributes}})
    session_data = data.get('data') or {}
    session_id = session_data.get('id') or ''
    checkout_url = (session_data.get('attributes') or {}).get('checkout_url') or ''
    if not session_id or not checkout_url:
        raise PayMongoError('PayMongo did not return a checkout URL.')
    return {'session_id': session_id, 'checkout_url': checkout_url}


def retrieve_paymongo_checkout_session(session_id):
    data = _paymongo_request('GET', f'checkout_sessions/{session_id}')
    return (data.get('data') or {}).get('attributes') or {}


def map_paymongo_payment_method(raw_method):
    normalized = (raw_method or '').strip().lower()
    return {
        'gcash': PaymentRecord.Method.PAYMONGO_GCASH,
        'card': PaymentRecord.Method.PAYMONGO_CARD,
        'paymaya': PaymentRecord.Method.PAYMONGO_MAYA,
        'maya': PaymentRecord.Method.PAYMONGO_MAYA,
        'qrph': PaymentRecord.Method.PAYMONGO_QRPH,
    }.get(normalized, PaymentRecord.Method.PAYMONGO_CHECKOUT)


def extract_paymongo_payment_outcome(attributes):
    payments = attributes.get('payments') or []
    paid_payment = None
    for item in payments:
        item_attrs = item.get('attributes') if isinstance(item, dict) else None
        if isinstance(item_attrs, dict) and item_attrs.get('status') == 'paid':
            paid_payment = item
            break
    payment_status = (attributes.get('payment_status') or '').lower()
    is_paid = payment_status == 'paid' or paid_payment is not None
    provider_payment_id = ''
    method_type = attributes.get('payment_method_used') or ''
    if paid_payment:
        provider_payment_id = paid_payment.get('id') or ''
        source = (paid_payment.get('attributes') or {}).get('source') or {}
        if isinstance(source, dict) and source.get('type'):
            method_type = source['type']
    return {
        'is_paid': is_paid,
        'status': payment_status or ('paid' if is_paid else 'unpaid'),
        'provider_payment_id': provider_payment_id,
        'method': map_paymongo_payment_method(method_type),
    }


def verify_paymongo_webhook_signature(raw_body, signature_header):
    secret = getattr(settings, 'PAYMONGO_WEBHOOK_SECRET', '').strip()
    if not secret or not signature_header:
        return False
    parts = {}
    for segment in signature_header.split(','):
        if '=' not in segment:
            continue
        key, value = segment.split('=', 1)
        parts[key.strip()] = value.strip()
    timestamp = parts.get('t', '')
    if not timestamp:
        return False
    expected_key = 'li' if paymongo_mode() == 'live' else 'te'
    provided = parts.get(expected_key) or ''
    if not provided:
        return False
    body_text = raw_body.decode('utf-8') if isinstance(raw_body, bytes) else str(raw_body)
    payload = f'{timestamp}.{body_text}'.encode('utf-8')
    digest = hmac.new(secret.encode('utf-8'), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, provided)
