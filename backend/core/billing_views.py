from datetime import timedelta
from decimal import Decimal
import json

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from .billing import (
    StripeError,
    apply_paid_payment,
    create_stripe_checkout_session,
    days_remaining,
    effective_subscription_status,
    ensure_organization_subscription,
    extract_stripe_payment_outcome,
    generate_invoice_number,
    grace_days_remaining,
    organization_usage,
    retrieve_stripe_checkout_session,
    stripe_configured,
    stripe_mode,
    stripe_payment_methods,
    verify_stripe_webhook_signature,
)
from .models import (
    Organization,
    OrganizationSubscription,
    PaymentRecord,
    SubscriptionPlan,
    SystemLog,
    User,
)
from .pagination import paginated_response
from .permissions import IsOrganizationAdmin
from .request_metadata import request_ip


class IsSystemAdmin(BasePermission):
    message = 'This billing management area is only available to System Administrators.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user.is_authenticated
            and user.role == User.Role.SYSTEM_ADMIN
        )


def _log_billing(request, activity):
    if request.user and request.user.is_authenticated:
        SystemLog.objects.create(
            user=request.user,
            activity=activity,
            ip_address=request_ip(request),
        )


def _serialize_plan(plan):
    return {
        'id': plan.pk,
        'code': plan.code,
        'name': plan.name,
        'description': plan.description,
        'billing_interval': plan.billing_interval,
        'billing_interval_label': plan.get_billing_interval_display(),
        'duration_days': plan.duration_days,
        'price_php': f'{plan.price_php:.2f}',
        'max_classrooms': plan.max_classrooms,
        'max_cameras': plan.max_cameras,
        'max_teachers': plan.max_teachers,
        'is_active': plan.is_active,
        'is_public': plan.is_public,
        'sort_order': plan.sort_order,
    }


def _usage_summary(organization_id, plan):
    usage = organization_usage(organization_id)
    summary = {}
    for resource, limit_field in (
        ('classrooms', 'max_classrooms'),
        ('cameras', 'max_cameras'),
        ('teachers', 'max_teachers'),
    ):
        used = usage[resource]
        limit = getattr(plan, limit_field)
        percent = min(100, round((used / limit) * 100)) if limit > 0 else 100
        summary[resource] = {
            'used': used,
            'limit': limit,
            'percent': percent,
            'at_limit': used >= limit,
        }
    return summary


def _serialize_subscription(subscription, *, include_usage=True):
    now = timezone.now()
    effective = effective_subscription_status(subscription, now)
    status_labels = dict(OrganizationSubscription.Status.choices)
    data = {
        'id': subscription.pk,
        'organization_id': subscription.organization_id,
        'organization_name': subscription.organization.organization_name,
        'organization_code': subscription.organization.organization_code,
        'plan': _serialize_plan(subscription.plan),
        'stored_status': subscription.status,
        'status': effective,
        'status_label': status_labels.get(effective, effective.title()),
        'current_period_start': subscription.current_period_start.isoformat(),
        'current_period_end': subscription.current_period_end.isoformat(),
        'days_remaining': days_remaining(subscription, now),
        'grace_period_days': subscription.grace_period_days,
        'grace_days_remaining': grace_days_remaining(subscription, now),
        'suspended_reason': subscription.suspended_reason,
        'can_start_sessions': effective != OrganizationSubscription.Status.SUSPENDED,
        'updated_at': subscription.updated_at.isoformat(),
    }
    if include_usage:
        data['usage'] = _usage_summary(subscription.organization_id, subscription.plan)
    return data


def _serialize_payment(record):
    return {
        'id': record.pk,
        'invoice_number': record.invoice_number,
        'organization_id': record.organization_id,
        'organization_name': record.organization.organization_name,
        'organization_code': record.organization.organization_code,
        'plan_id': record.plan_id,
        'plan_code': record.plan.code,
        'plan_name': record.plan.name,
        'amount_php': f'{record.amount_php:.2f}',
        'currency': record.currency,
        'method': record.method,
        'method_label': record.get_method_display(),
        'status': record.status,
        'status_label': record.get_status_display(),
        'provider_session_id': record.provider_session_id,
        'reference_number': record.reference_number,
        'checkout_url': record.checkout_url if record.status == PaymentRecord.Status.PENDING else '',
        'period_start': record.period_start.isoformat() if record.period_start else None,
        'period_end': record.period_end.isoformat() if record.period_end else None,
        'paid_at': record.paid_at.isoformat() if record.paid_at else None,
        'approved_by_name': (
            (record.approved_by.get_full_name() or record.approved_by.username)
            if record.approved_by_id else ''
        ),
        'notes': record.notes,
        'created_at': record.created_at.isoformat(),
    }


class SubscriptionPlanWriteSerializer(serializers.ModelSerializer):
    code = serializers.SlugField(max_length=30)
    price_php = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal('0.00'),
    )

    class Meta:
        model = SubscriptionPlan
        fields = (
            'code',
            'name',
            'description',
            'billing_interval',
            'duration_days',
            'price_php',
            'max_classrooms',
            'max_cameras',
            'max_teachers',
            'is_active',
            'is_public',
            'sort_order',
        )

    def validate_code(self, value):
        cleaned = value.strip().lower()
        existing = SubscriptionPlan.objects.filter(code__iexact=cleaned)
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError('A subscription plan with this code already exists.')
        return cleaned

    def validate_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Plan name is required.')
        return cleaned


class OrgInvoiceRequestSerializer(serializers.Serializer):
    plan_id = serializers.IntegerField(min_value=1)
    reference_number = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default='')
    accepted_terms = serializers.BooleanField(required=True)

    def validate_accepted_terms(self, value):
        if not value:
            raise serializers.ValidationError(
                'You must read and accept the Terms of Service and Privacy Policy before submitting payment.'
            )
        return value


class OrgCheckoutRequestSerializer(serializers.Serializer):
    plan_id = serializers.IntegerField(min_value=1)
    accepted_terms = serializers.BooleanField(required=True)

    def validate_accepted_terms(self, value):
        if not value:
            raise serializers.ValidationError(
                'You must read and accept the Terms of Service and Privacy Policy before proceeding to Stripe checkout.'
            )
        return value


class OrgCheckoutVerifySerializer(serializers.Serializer):
    invoice_number = serializers.CharField(max_length=40)


class AdminSubscriptionUpdateSerializer(serializers.Serializer):
    plan_id = serializers.IntegerField(min_value=1, required=False)
    action = serializers.ChoiceField(
        choices=('activate', 'extend', 'suspend', 'reactivate'),
        required=False,
    )
    extend_days = serializers.IntegerField(min_value=1, max_value=365, required=False)
    grace_period_days = serializers.IntegerField(min_value=0, max_value=30, required=False)
    suspended_reason = serializers.CharField(max_length=255, required=False, allow_blank=True)


class AdminPaymentCreateSerializer(serializers.Serializer):
    organization_id = serializers.IntegerField(min_value=1)
    plan_id = serializers.IntegerField(min_value=1)
    reference_number = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default='')


class AdminPaymentActionSerializer(serializers.Serializer):
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)


# ─────────────────────────────────────────────────────────────────────────────
# Organization Administrator Billing Views
# ─────────────────────────────────────────────────────────────────────────────


class OrgBillingOverviewView(APIView):
    permission_classes = [IsOrganizationAdmin]

    def get(self, request):
        subscription = ensure_organization_subscription(request.user.organization)
        plans = SubscriptionPlan.objects.filter(
            is_active=True,
            is_public=True,
        ).order_by('sort_order', 'price_php', 'pk')
        payments = (
            PaymentRecord.objects.filter(organization=request.user.organization)
            .select_related('organization', 'plan', 'approved_by')
            .order_by('-created_at', '-pk')[:200]
        )
        return Response({
            'subscription': _serialize_subscription(subscription, include_usage=True),
            'plans': [_serialize_plan(plan) for plan in plans],
            'payments': [_serialize_payment(item) for item in payments],
            'stripe': {
                'configured': stripe_configured(),
                'mode': stripe_mode(),
                'methods': stripe_payment_methods(),
            },
        })


class OrgBillingInvoiceCreateView(APIView):
    permission_classes = [IsOrganizationAdmin]

    def post(self, request):
        serializer = OrgInvoiceRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = SubscriptionPlan.objects.filter(
            pk=serializer.validated_data['plan_id'],
            is_active=True,
            is_public=True,
        ).first()
        if plan is None:
            raise serializers.ValidationError({'plan_id': 'Select an active monthly subscription plan.'})
        if plan.price_php <= Decimal('0.00'):
            raise serializers.ValidationError({'plan_id': 'Select a paid monthly plan to request an invoice.'})

        subscription = ensure_organization_subscription(request.user.organization)
        record = PaymentRecord.objects.create(
            organization=request.user.organization,
            subscription=subscription,
            plan=plan,
            invoice_number=generate_invoice_number(),
            amount_php=plan.price_php,
            currency='PHP',
            method=PaymentRecord.Method.INSTITUTIONAL_INVOICE,
            status=PaymentRecord.Status.PENDING,
            reference_number=serializer.validated_data['reference_number'].strip(),
            notes=serializer.validated_data['notes'].strip(),
            created_by=request.user,
        )
        record = PaymentRecord.objects.select_related('organization', 'plan', 'approved_by').get(pk=record.pk)
        _log_billing(
            request,
            f'Accepted Terms & Privacy Policy and requested institutional invoice {record.invoice_number} for {plan.name} (PHP {plan.price_php:.2f}).',
        )
        return Response({'payment': _serialize_payment(record)}, status=status.HTTP_201_CREATED)


class OrgBillingCheckoutCreateView(APIView):
    permission_classes = [IsOrganizationAdmin]

    def post(self, request):
        if not stripe_configured():
            raise serializers.ValidationError({
                'detail': (
                    'Online Stripe checkout is not configured on this server yet. '
                    'Use Institutional Invoice / PO instead or configure STRIPE_SECRET_KEY.'
                ),
            })
        serializer = OrgCheckoutRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = SubscriptionPlan.objects.filter(
            pk=serializer.validated_data['plan_id'],
            is_active=True,
            is_public=True,
        ).first()
        if plan is None:
            raise serializers.ValidationError({'plan_id': 'Select an active monthly subscription plan.'})
        if plan.price_php < Decimal('30.00'):
            raise serializers.ValidationError({
                'plan_id': 'Stripe checkout requires a paid plan of at least PHP 30.00.',
            })

        subscription = ensure_organization_subscription(request.user.organization)
        invoice_number = generate_invoice_number()
        record = PaymentRecord.objects.create(
            organization=request.user.organization,
            subscription=subscription,
            plan=plan,
            invoice_number=invoice_number,
            amount_php=plan.price_php,
            currency='PHP',
            method=PaymentRecord.Method.STRIPE_CHECKOUT,
            status=PaymentRecord.Status.PENDING,
            reference_number=invoice_number,
            created_by=request.user,
        )

        frontend_base = getattr(settings, 'FRONTEND_URL', 'http://localhost:5173').rstrip('/')
        success_url = f'{frontend_base}/billing?checkout=success&invoice={invoice_number}'
        cancel_url = f'{frontend_base}/billing?checkout=cancelled&invoice={invoice_number}'
        billing_email = request.user.organization.contact_email or request.user.email

        try:
            checkout = create_stripe_checkout_session(
                record,
                success_url=success_url,
                cancel_url=cancel_url,
                billing_email=billing_email,
            )
        except StripeError as error:
            record.status = PaymentRecord.Status.FAILED
            record.notes = str(error)[:500]
            record.save(update_fields=['status', 'notes', 'updated_at'])
            raise serializers.ValidationError({'detail': str(error)}) from error

        record.provider_session_id = checkout['session_id']
        record.checkout_url = checkout['checkout_url']
        record.save(update_fields=['provider_session_id', 'checkout_url', 'updated_at'])
        record = PaymentRecord.objects.select_related('organization', 'plan', 'approved_by').get(pk=record.pk)
        _log_billing(
            request,
            f'Accepted Terms & Privacy Policy and started Stripe checkout {record.invoice_number} for {plan.name} (PHP {plan.price_php:.2f}).',
        )
        return Response(
            {
                'payment': _serialize_payment(record),
                'checkout_url': checkout['checkout_url'],
            },
            status=status.HTTP_201_CREATED,
        )


class OrgBillingCheckoutVerifyView(APIView):
    permission_classes = [IsOrganizationAdmin]

    def post(self, request):
        serializer = OrgCheckoutVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = get_object_or_404(
            PaymentRecord.objects.select_related('organization', 'subscription', 'plan', 'approved_by'),
            organization=request.user.organization,
            invoice_number=serializer.validated_data['invoice_number'].strip(),
        )
        if record.status == PaymentRecord.Status.PAID:
            subscription = ensure_organization_subscription(request.user.organization)
            return Response({
                'paid': True,
                'already_processed': True,
                'payment': _serialize_payment(record),
                'subscription': _serialize_subscription(subscription, include_usage=True),
            })
        if not record.provider_session_id:
            raise serializers.ValidationError({
                'detail': 'This invoice is not linked to a Stripe checkout session.',
            })

        try:
            session_data = retrieve_stripe_checkout_session(record.provider_session_id)
        except StripeError as error:
            raise serializers.ValidationError({'detail': str(error)}) from error

        outcome = extract_stripe_payment_outcome(session_data)
        if outcome['is_paid']:
            record, applied = apply_paid_payment(
                record,
                provider_payment_id=outcome['provider_payment_id'],
                method=outcome['method'],
            )
            if applied:
                _log_billing(
                    request,
                    f'Confirmed Stripe payment {record.invoice_number} for {record.plan.name}.',
                )
        subscription = ensure_organization_subscription(request.user.organization)
        record = PaymentRecord.objects.select_related('organization', 'plan', 'approved_by').get(pk=record.pk)
        return Response({
            'paid': record.status == PaymentRecord.Status.PAID,
            'already_processed': False,
            'payment': _serialize_payment(record),
            'subscription': _serialize_subscription(subscription, include_usage=True),
        })


class StripeWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        signature = request.headers.get('Stripe-Signature', '')
        if not verify_stripe_webhook_signature(request.body, signature):
            return Response(
                {'detail': 'Invalid webhook signature.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            payload = json.loads(request.body.decode('utf-8'))
        except ValueError:
            return Response({'detail': 'Invalid JSON payload.'}, status=status.HTTP_400_BAD_REQUEST)

        event_type = payload.get('type') or ''
        if event_type not in ('checkout.session.completed', 'checkout.session.async_payment_succeeded'):
            return Response({'received': True, 'ignored': True})

        session_obj = (payload.get('data') or {}).get('object') or {}
        session_id = session_obj.get('id') or ''
        if not session_id:
            return Response({'received': True, 'ignored': True})

        record = (
            PaymentRecord.objects.select_related('organization', 'subscription', 'plan')
            .filter(provider_session_id=session_id)
            .first()
        )
        if record is None:
            return Response({'received': True, 'matched': False})

        outcome = extract_stripe_payment_outcome(session_obj)
        if not outcome['is_paid']:
            return Response({'received': True, 'matched': True, 'applied': False})

        record, applied = apply_paid_payment(
            record,
            provider_payment_id=outcome['provider_payment_id'],
            method=outcome['method'],
        )
        return Response({'received': True, 'matched': True, 'applied': applied})


# ─────────────────────────────────────────────────────────────────────────────
# System Administrator Billing & Plans Views
# ─────────────────────────────────────────────────────────────────────────────


class AdminSubscriptionPlanListCreateView(APIView):
    permission_classes = [IsSystemAdmin]

    def get(self, request):
        plans = SubscriptionPlan.objects.order_by('sort_order', 'price_php', 'pk')
        return Response({'results': [_serialize_plan(plan) for plan in plans]})

    def post(self, request):
        serializer = SubscriptionPlanWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            plan = serializer.save()
        except IntegrityError as error:
            raise serializers.ValidationError({
                'code': 'A subscription plan with this code already exists.',
            }) from error
        _log_billing(
            request,
            f'Created subscription plan {plan.code} ({plan.name}, PHP {plan.price_php:.2f}/mo).',
        )
        return Response(_serialize_plan(plan), status=status.HTTP_201_CREATED)


class AdminSubscriptionPlanDetailView(APIView):
    permission_classes = [IsSystemAdmin]

    def patch(self, request, pk):
        plan = get_object_or_404(SubscriptionPlan, pk=pk)
        serializer = SubscriptionPlanWriteSerializer(plan, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            plan = serializer.save()
        except IntegrityError as error:
            raise serializers.ValidationError({
                'code': 'A subscription plan with this code already exists.',
            }) from error
        _log_billing(
            request,
            f'Updated subscription plan {plan.code} ({plan.name}, PHP {plan.price_php:.2f}/mo, '
            f'limits {plan.max_classrooms}/{plan.max_cameras}/{plan.max_teachers}).',
        )
        return Response(_serialize_plan(plan))


class AdminOrganizationSubscriptionListView(APIView):
    permission_classes = [IsSystemAdmin]

    def get(self, request):
        organizations = Organization.objects.filter(archived_at__isnull=True).order_by('organization_name', 'pk')
        for org in organizations:
            ensure_organization_subscription(org)

        all_subscriptions = (
            OrganizationSubscription.objects.select_related('organization', 'plan')
            .filter(organization__archived_at__isnull=True)
            .order_by('organization__organization_name', 'pk')
        )
        all_rows = [_serialize_subscription(sub, include_usage=True) for sub in all_subscriptions]
        rows = list(all_rows)
        search = request.query_params.get('search', '').strip().lower()
        if search:
            rows = [
                row for row in rows
                if search in row['organization_name'].lower()
                or search in row['organization_code'].lower()
                or search in row['plan']['name'].lower()
            ]
        status_filter = request.query_params.get('status', '').strip()
        if status_filter == 'at_risk':
            rows = [row for row in rows if row['status'] in ('past_due', 'suspended')]
        elif status_filter and status_filter != 'all':
            rows = [row for row in rows if row['status'] == status_filter]
        pending_invoices = PaymentRecord.objects.filter(
            status=PaymentRecord.Status.PENDING,
            organization__archived_at__isnull=True,
        ).count()
        collected_total = (
            PaymentRecord.objects.filter(
                status=PaymentRecord.Status.PAID,
                organization__archived_at__isnull=True,
            ).aggregate(total=Sum('amount_php'))['total']
            or Decimal('0.00')
        )
        return Response({
            'results': rows,
            'summary': {
                'total': len(all_rows),
                'active': sum(1 for row in all_rows if row['status'] == 'active'),
                'trial': sum(1 for row in all_rows if row['status'] == 'trial'),
                'past_due': sum(1 for row in all_rows if row['status'] == 'past_due'),
                'suspended': sum(1 for row in all_rows if row['status'] == 'suspended'),
                'pending_invoices': pending_invoices,
                'collected_total_php': f'{collected_total:.2f}',
            },
        })


class AdminOrganizationSubscriptionUpdateView(APIView):
    permission_classes = [IsSystemAdmin]

    @transaction.atomic
    def patch(self, request, org_id):
        organization = get_object_or_404(Organization, pk=org_id, archived_at__isnull=True)
        subscription = ensure_organization_subscription(organization)
        subscription = (
            OrganizationSubscription.objects.select_for_update()
            .select_related('organization', 'plan')
            .get(pk=subscription.pk)
        )
        serializer = AdminSubscriptionUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        changes = []
        if 'plan_id' in data:
            plan = get_object_or_404(SubscriptionPlan, pk=data['plan_id'])
            if subscription.plan_id != plan.pk:
                subscription.plan = plan
                changes.append(f'plan={plan.code}')

        if 'grace_period_days' in data:
            subscription.grace_period_days = data['grace_period_days']
            changes.append(f'grace_days={subscription.grace_period_days}')

        action = data.get('action')
        now = timezone.now()
        if action == 'suspend':
            subscription.status = OrganizationSubscription.Status.SUSPENDED
            subscription.suspended_reason = (data.get('suspended_reason') or 'Suspended by System Administrator.').strip()
            changes.append('status=suspended')
        elif action == 'reactivate':
            subscription.status = OrganizationSubscription.Status.ACTIVE
            subscription.suspended_reason = ''
            if subscription.current_period_end <= now:
                subscription.current_period_start = now
                subscription.current_period_end = now + timedelta(days=subscription.plan.duration_days)
            changes.append('status=active')
        elif action == 'activate':
            days = data.get('extend_days') or subscription.plan.duration_days
            subscription.status = OrganizationSubscription.Status.ACTIVE
            subscription.suspended_reason = ''
            subscription.current_period_start = now
            subscription.current_period_end = now + timedelta(days=days)
            changes.append(f'activated({days}d)')
        elif action == 'extend':
            days = data.get('extend_days') or subscription.plan.duration_days
            base = subscription.current_period_end if subscription.current_period_end > now else now
            subscription.current_period_end = base + timedelta(days=days)
            if subscription.status != OrganizationSubscription.Status.SUSPENDED:
                subscription.status = OrganizationSubscription.Status.ACTIVE
            changes.append(f'extended(+{days}d)')

        subscription.save()
        if changes:
            _log_billing(
                request,
                f'Updated subscription for {organization.organization_code}: {", ".join(changes)}.',
            )
        return Response(_serialize_subscription(subscription, include_usage=True))


class AdminPaymentRecordListCreateView(APIView):
    permission_classes = [IsSystemAdmin]

    def get(self, request):
        records = PaymentRecord.objects.select_related(
            'organization', 'plan', 'approved_by',
        ).order_by('-created_at', '-pk')
        status_filter = request.query_params.get('status', '').strip()
        if status_filter and status_filter != 'all':
            records = records.filter(status=status_filter)
        method_filter = request.query_params.get('method', '').strip()
        if method_filter == 'stripe':
            records = records.filter(
                method__in=(
                    PaymentRecord.Method.STRIPE_CHECKOUT,
                    PaymentRecord.Method.STRIPE_CARD,
                ),
            )
        elif method_filter and method_filter != 'all':
            records = records.filter(method=method_filter)
        search = request.query_params.get('search', '').strip()
        if search:
            records = records.filter(
                Q(invoice_number__icontains=search)
                | Q(reference_number__icontains=search)
                | Q(organization__organization_name__icontains=search)
                | Q(organization__organization_code__icontains=search)
            )
        return paginated_response(
            request,
            records,
            lambda page: [_serialize_payment(item) for item in page],
        )

    def post(self, request):
        serializer = AdminPaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        organization = get_object_or_404(
            Organization,
            pk=serializer.validated_data['organization_id'],
            archived_at__isnull=True,
        )
        plan = get_object_or_404(SubscriptionPlan, pk=serializer.validated_data['plan_id'])
        subscription = ensure_organization_subscription(organization)
        record = PaymentRecord.objects.create(
            organization=organization,
            subscription=subscription,
            plan=plan,
            invoice_number=generate_invoice_number(),
            amount_php=plan.price_php,
            currency='PHP',
            method=PaymentRecord.Method.INSTITUTIONAL_INVOICE,
            status=PaymentRecord.Status.PENDING,
            reference_number=serializer.validated_data['reference_number'].strip(),
            notes=serializer.validated_data['notes'].strip(),
            created_by=request.user,
        )
        record, _ = apply_paid_payment(record, approved_by=request.user)
        record = PaymentRecord.objects.select_related('organization', 'plan', 'approved_by').get(pk=record.pk)
        subscription = ensure_organization_subscription(organization)
        _log_billing(
            request,
            f'Recorded and approved payment {record.invoice_number} for '
            f'{organization.organization_code} ({plan.name}, PHP {plan.price_php:.2f}).',
        )
        return Response(
            {
                'payment': _serialize_payment(record),
                'subscription': _serialize_subscription(subscription, include_usage=True),
            },
            status=status.HTTP_201_CREATED,
        )


class AdminPaymentApproveView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request, pk):
        serializer = AdminPaymentActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = get_object_or_404(
            PaymentRecord.objects.select_related('organization', 'subscription', 'plan', 'approved_by'),
            pk=pk,
        )
        if record.status not in (PaymentRecord.Status.PENDING, PaymentRecord.Status.PAID):
            raise serializers.ValidationError({
                'detail': f'Cannot approve a payment record with status "{record.get_status_display()}".',
            })
        notes = serializer.validated_data.get('notes')
        record, applied = apply_paid_payment(
            record,
            approved_by=request.user,
            notes=notes.strip() if notes is not None else None,
        )
        if applied:
            _log_billing(
                request,
                f'Approved payment {record.invoice_number} for '
                f'{record.organization.organization_code} ({record.plan.name}, PHP {record.amount_php:.2f}).',
            )
        record = PaymentRecord.objects.select_related('organization', 'plan', 'approved_by').get(pk=record.pk)
        subscription = ensure_organization_subscription(record.organization)
        return Response({
            'applied': applied,
            'payment': _serialize_payment(record),
            'subscription': _serialize_subscription(subscription, include_usage=True),
        })


class AdminPaymentRejectView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request, pk):
        serializer = AdminPaymentActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = get_object_or_404(
            PaymentRecord.objects.select_related('organization', 'plan', 'approved_by'),
            pk=pk,
        )
        if record.status != PaymentRecord.Status.PENDING:
            raise serializers.ValidationError({
                'detail': 'Only pending payment records can be voided.',
            })
        record.status = PaymentRecord.Status.VOID
        if 'notes' in serializer.validated_data:
            record.notes = serializer.validated_data['notes'].strip()
        record.approved_by = request.user
        record.save(update_fields=['status', 'notes', 'approved_by', 'updated_at'])
        _log_billing(
            request,
            f'Voided pending payment {record.invoice_number} for {record.organization.organization_code}.',
        )
        return Response({'payment': _serialize_payment(record)})
