from datetime import timedelta
from decimal import Decimal
import hashlib
import hmac
import json
import time
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from core.billing import ensure_default_plans, ensure_organization_subscription
from core.models import (
    Camera,
    Classroom,
    ClassroomSession,
    Organization,
    OrganizationSubscription,
    PaymentRecord,
    Presentation,
    PresentationSlide,
    Subject,
    SubscriptionPlan,
    SystemLog,
    User,
)


class BillingAndQuotaTests(APITestCase):
    def setUp(self):
        self.plans = ensure_default_plans()
        self.system_admin = User.objects.create_user(
            username='sysadmin_bill',
            email='sysadmin_bill@tagad.test',
            password='StrongPassword123!',
            first_name='System',
            last_name='Admin',
            role=User.Role.SYSTEM_ADMIN,
            status=User.Status.ACTIVE,
            is_staff=True,
            is_superuser=True,
        )
        self.org_a = Organization.objects.create(
            organization_name='Alpha School',
            organization_code='ALPHA',
            contact_email='finance@alpha.test',
        )
        self.org_b = Organization.objects.create(
            organization_name='Beta College',
            organization_code='BETA',
            contact_email='finance@beta.test',
        )
        self.org_admin_a = User.objects.create_user(
            username='admin_a_bill',
            email='admin_a_bill@alpha.test',
            password='StrongPassword123!',
            first_name='Alpha',
            last_name='Admin',
            role=User.Role.ORG_ADMIN,
            organization=self.org_a,
        )
        self.org_admin_b = User.objects.create_user(
            username='admin_b_bill',
            email='admin_b_bill@beta.test',
            password='StrongPassword123!',
            first_name='Beta',
            last_name='Admin',
            role=User.Role.ORG_ADMIN,
            organization=self.org_b,
        )
        self.teacher_a = User.objects.create_user(
            username='teacher_a_bill',
            email='teacher_a_bill@alpha.test',
            password='StrongPassword123!',
            first_name='Alice',
            last_name='Teacher',
            role=User.Role.TEACHER,
            organization=self.org_a,
        )
        self.sub_a = ensure_organization_subscription(
            self.org_a,
            plan=self.plans['starter'],
            status=OrganizationSubscription.Status.TRIAL,
            duration_days=30,
        )
        self.sub_b = ensure_organization_subscription(
            self.org_b,
            plan=self.plans['starter'],
            status=OrganizationSubscription.Status.ACTIVE,
            duration_days=30,
        )

    def _create_ready_session_prereqs(self):
        room = Classroom.objects.create(organization=self.org_a, room_code='RM-101')
        subject = Subject.objects.create(
            classroom=room,
            teacher=self.teacher_a,
            subject_code='CS101',
            subject_name='Intro to CS',
        )
        presentation = Presentation.objects.create(
            user=self.teacher_a,
            title='Week 1 Slides',
            file_name='week1.pdf',
            file_type=Presentation.FileType.PDF,
            processing_status=Presentation.ProcessingStatus.READY,
            total_slides=1,
        )
        PresentationSlide.objects.create(
            presentation=presentation,
            slide_number=1,
            slide_title='Slide 1',
        )
        return room, subject, presentation

    def test_default_plans_exclude_free_pilot_tier_and_default_to_starter(self):
        self.assertEqual(set(self.plans.keys()), {'starter', 'standard', 'campus'})
        self.assertFalse(SubscriptionPlan.objects.filter(code='pilot').exists())
        fresh_org = Organization.objects.create(
            organization_name='Gamma Academy',
            organization_code='GAMMA',
        )
        sub = ensure_organization_subscription(fresh_org)
        self.assertEqual(sub.plan.code, 'starter')
        self.assertGreater(sub.plan.price_php, Decimal('0.00'))

    def test_new_organization_starts_locked_awaiting_payment_and_grace_period_notifies_without_locking(self):
        # System Admin creates a brand-new organization -> starts suspended awaiting first payment
        self.client.force_authenticate(self.system_admin)
        org_resp = self.client.post(
            reverse('organization-list'),
            {
                'organization_name': 'Unpaid College',
                'organization_code': 'UNPAID1',
                'address': 'Davao City',
                'contact_email': 'finance@unpaid.edu',
            },
            format='json',
        )
        self.assertEqual(org_resp.status_code, 201, org_resp.data)
        new_org = Organization.objects.get(pk=org_resp.data['id'])
        new_admin = User.objects.create_user(
            username='unpaid.admin',
            email='admin@unpaid.edu',
            password='StrongPassword123!',
            first_name='Unpaid',
            last_name='Admin',
            role=User.Role.ORG_ADMIN,
            organization=new_org,
        )

        # /api/auth/me/ reports subscription_locked=True so frontend forces them to /billing
        self.client.force_authenticate(new_admin)
        me_locked = self.client.get(reverse('current-user'))
        self.assertEqual(me_locked.status_code, 200)
        self.assertEqual(me_locked.data['subscription_status'], OrganizationSubscription.Status.SUSPENDED)
        self.assertTrue(me_locked.data['subscription_locked'])
        self.assertFalse(me_locked.data['in_grace_period'])
        self.assertIn('payment required', me_locked.data['subscription_reason'].lower())

        # Put org into grace period (past_due) -> notified, NOT locked
        sub = OrganizationSubscription.objects.get(organization=new_org)
        sub.status = OrganizationSubscription.Status.ACTIVE
        sub.current_period_start = timezone.now() - timedelta(days=32)
        sub.current_period_end = timezone.now() - timedelta(days=2)
        sub.grace_period_days = 5
        sub.suspended_reason = ''
        sub.save()

        me_grace = self.client.get(reverse('current-user'))
        self.assertEqual(me_grace.status_code, 200)
        self.assertEqual(me_grace.data['subscription_status'], OrganizationSubscription.Status.PAST_DUE)
        self.assertFalse(me_grace.data['subscription_locked'])
        self.assertTrue(me_grace.data['in_grace_period'])
        self.assertGreaterEqual(me_grace.data['grace_days_remaining'], 2)

        # Classroom creation still works during grace period
        room_ok = self.client.post(
            reverse('classroom-list'),
            {'organization': new_org.pk, 'room_code': 'GRACE-101'},
            format='json',
        )
        self.assertEqual(room_ok.status_code, 201, room_ok.data)

    def test_role_boundaries_and_tenant_isolation(self):
        # Teacher cannot access org billing or platform billing
        self.client.force_authenticate(self.teacher_a)
        self.assertEqual(self.client.get(reverse('org-billing-overview')).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin-billing-plans')).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin-billing-subscriptions')).status_code, 403)

        # Org Admin cannot access platform billing
        self.client.force_authenticate(self.org_admin_a)
        self.assertEqual(self.client.get(reverse('admin-billing-plans')).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin-billing-subscriptions')).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin-billing-payments')).status_code, 403)

        # Org B submits an invoice; Org A must never see it
        self.client.force_authenticate(self.org_admin_b)
        inv_resp = self.client.post(
            reverse('org-billing-invoice'),
            {'plan_id': self.plans['standard'].pk, 'reference_number': 'PO-BETA-1', 'accepted_terms': True},
            format='json',
        )
        self.assertEqual(inv_resp.status_code, 201)

        self.client.force_authenticate(self.org_admin_a)
        overview = self.client.get(reverse('org-billing-overview'))
        self.assertEqual(overview.status_code, 200)
        self.assertEqual(overview.data['subscription']['organization_code'], 'ALPHA')
        self.assertEqual(overview.data['payments'], [])
        self.assertEqual(len(overview.data['plans']), 3)

    def test_quota_enforcement_for_classrooms_cameras_and_teachers(self):
        tight_plan = SubscriptionPlan.objects.create(
            code='tiny',
            name='Tiny Test',
            price_php=Decimal('999.00'),
            duration_days=30,
            max_classrooms=1,
            max_cameras=2,
            max_teachers=1,
        )
        self.sub_a.plan = tight_plan
        self.sub_a.status = OrganizationSubscription.Status.ACTIVE
        self.sub_a.save(update_fields=['plan', 'status'])

        self.client.force_authenticate(self.org_admin_a)

        # Classroom quota: 1 allowed, 2nd blocked
        r1 = self.client.post(
            reverse('classroom-list'),
            {'organization': self.org_a.pk, 'room_code': 'RM-1'},
            format='json',
        )
        self.assertEqual(r1.status_code, 201, r1.data)
        room1_id = r1.data['id']

        r2 = self.client.post(
            reverse('classroom-list'),
            {'organization': self.org_a.pk, 'room_code': 'RM-2'},
            format='json',
        )
        self.assertEqual(r2.status_code, 400)
        self.assertIn('allows up to 1 classrooms', str(r2.data))

        # Archiving RM-1 frees quota so RM-2 succeeds, then restoring RM-1 is blocked
        self.assertEqual(self.client.delete(reverse('classroom-detail', args=[room1_id])).status_code, 204)
        r2_ok = self.client.post(
            reverse('classroom-list'),
            {'organization': self.org_a.pk, 'room_code': 'RM-2'},
            format='json',
        )
        self.assertEqual(r2_ok.status_code, 201, r2_ok.data)
        room2_id = r2_ok.data['id']
        restore_blocked = self.client.post(reverse('classroom-restore', args=[room1_id]))
        self.assertEqual(restore_blocked.status_code, 400)
        self.assertIn('allows up to 1 classrooms', str(restore_blocked.data))

        # Camera quota: 2 allowed, 3rd blocked (and Quick Setup respects batch limit)
        c1 = self.client.post(
            reverse('camera-list'),
            {'classroom': room2_id, 'camera_name': 'Front Cam', 'position': Camera.Position.FRONT},
            format='json',
        )
        self.assertEqual(c1.status_code, 201, c1.data)
        c2 = self.client.post(
            reverse('camera-list'),
            {'classroom': room2_id, 'camera_name': 'Left Cam', 'position': Camera.Position.LEFT},
            format='json',
        )
        self.assertEqual(c2.status_code, 201, c2.data)
        c3 = self.client.post(
            reverse('camera-list'),
            {'classroom': room2_id, 'camera_name': 'Right Cam', 'position': Camera.Position.RIGHT},
            format='json',
        )
        self.assertEqual(c3.status_code, 400)
        self.assertIn('allows up to 2 cameras', str(c3.data))

        # Teacher quota: 1 already active (teacher_a), adding 2nd blocked
        t2 = self.client.post(
            reverse('user-list'),
            {
                'username': 'teacher2_quota',
                'email': 'teacher2_quota@alpha.test',
                'first_name': 'Bob',
                'last_name': 'Blocked',
                'role': User.Role.TEACHER,
                'password': 'StrongPassword123!',
            },
            format='json',
        )
        self.assertEqual(t2.status_code, 400)
        self.assertIn('allows up to 1 active teachers', str(t2.data))

        # Self-registration via org code also enforces teacher quota
        self.client.force_authenticate(None)
        reg = self.client.post(
            reverse('register'),
            {
                'username': 'selfreg_blocked',
                'email': 'selfreg_blocked@alpha.test',
                'first_name': 'Self',
                'last_name': 'Reg',
                'organization_code': 'ALPHA',
                'password': 'StrongPassword123!',
                'password_confirmation': 'StrongPassword123!',
            },
            format='json',
        )
        self.assertEqual(reg.status_code, 400)
        self.assertIn('allows up to 1 active teachers', str(reg.data))

    def test_institutional_invoice_approval_early_renewal_and_audit_log(self):
        self.client.force_authenticate(self.org_admin_a)
        invoice_resp = self.client.post(
            reverse('org-billing-invoice'),
            {
                'plan_id': self.plans['starter'].pk,
                'reference_number': 'PO-2026-88',
                'notes': 'School finance transfer',
                'accepted_terms': True,
            },
            format='json',
        )
        self.assertEqual(invoice_resp.status_code, 201)
        payment_id = invoice_resp.data['payment']['id']
        self.assertEqual(invoice_resp.data['payment']['status'], 'pending')

        # System Admin approves -> activates Starter plan & logs event
        self.client.force_authenticate(self.system_admin)
        approve_resp = self.client.post(reverse('admin-billing-payment-approve', args=[payment_id]), {}, format='json')
        self.assertEqual(approve_resp.status_code, 200)
        self.assertTrue(approve_resp.data['applied'])
        self.assertEqual(approve_resp.data['payment']['status'], 'paid')
        self.assertEqual(approve_resp.data['subscription']['plan']['code'], 'starter')
        self.assertEqual(approve_resp.data['subscription']['status'], 'active')

        self.sub_a.refresh_from_db()
        first_end = self.sub_a.current_period_end

        # Approving again is strictly idempotent (does not double-extend)
        repeat_resp = self.client.post(reverse('admin-billing-payment-approve', args=[payment_id]), {}, format='json')
        self.assertEqual(repeat_resp.status_code, 200)
        self.assertFalse(repeat_resp.data['applied'])
        self.sub_a.refresh_from_db()
        self.assertEqual(self.sub_a.current_period_end, first_end)

        # Early renewal on the same active plan extends from existing period end (+30 days)
        renew_resp = self.client.post(
            reverse('admin-billing-payments'),
            {
                'organization_id': self.org_a.pk,
                'plan_id': self.plans['starter'].pk,
                'reference_number': 'OR-2026-99',
            },
            format='json',
        )
        self.assertEqual(renew_resp.status_code, 201)
        self.sub_a.refresh_from_db()
        self.assertEqual(self.sub_a.current_period_end, first_end + timedelta(days=30))

        # Audit logs recorded both invoice request (with terms acceptance) and approval
        self.assertTrue(SystemLog.objects.filter(activity__icontains='Approved payment').exists())
        self.assertTrue(SystemLog.objects.filter(activity__icontains='requested institutional invoice').exists())
        self.assertTrue(SystemLog.objects.filter(activity__icontains='Accepted Terms & Privacy Policy').exists())

    def test_past_due_grace_vs_suspended_session_blocking_and_readonly_history(self):
        _, subject, presentation = self._create_ready_session_prereqs()
        completed_session = ClassroomSession.objects.create(
            user=self.teacher_a,
            subject=subject,
            presentation=presentation,
            session_date=timezone.localdate(),
            started_at=timezone.now() - timedelta(hours=2),
            ended_at=timezone.now() - timedelta(hours=1),
        )

        # Put org_a into 5-day grace period (2 days past end): still allowed to start sessions
        now = timezone.now()
        self.sub_a.current_period_start = now - timedelta(days=32)
        self.sub_a.current_period_end = now - timedelta(days=2)
        self.sub_a.grace_period_days = 5
        self.sub_a.status = OrganizationSubscription.Status.ACTIVE
        self.sub_a.save()

        self.client.force_authenticate(self.org_admin_a)
        opts_admin = self.client.get(reverse('session-options'))
        self.assertEqual(opts_admin.status_code, 200)
        self.assertFalse(opts_admin.data['subscription_blocked'])
        self.assertTrue(opts_admin.data['subscription_past_due'])

        # Past grace period -> effectively suspended
        self.sub_a.current_period_end = now - timedelta(days=7)
        self.sub_a.save(update_fields=['current_period_end'])

        self.client.force_authenticate(self.teacher_a)
        opts_teacher = self.client.get(reverse('session-options'))
        self.assertTrue(opts_teacher.data['subscription_blocked'])
        self.assertIn('contact your Organization Administrator', opts_teacher.data['subscription_message'])
        self.assertFalse(opts_teacher.data['subscription_past_due'])

        prepare_resp = self.client.post(
            reverse('session-prepare'),
            {'subject': subject.pk, 'presentation': presentation.pk, 'cameras': []},
            format='json',
        )
        self.assertEqual(prepare_resp.status_code, 400)
        self.assertIn('paused for your organization', str(prepare_resp.data))

        # Historical analytics remain readable while suspended
        analytics_resp = self.client.get(reverse('session-analytics', args=[completed_session.pk]))
        self.assertEqual(analytics_resp.status_code, 200)

    @override_settings(
        STRIPE_SECRET_KEY='',
        STRIPE_WEBHOOK_SECRET='',
    )
    def test_stripe_unconfigured_returns_actionable_error(self):
        self.client.force_authenticate(self.org_admin_a)
        resp = self.client.post(
            reverse('org-billing-checkout'),
            {'plan_id': self.plans['starter'].pk},
            format='json',
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('not configured', str(resp.data))

    @override_settings(
        STRIPE_SECRET_KEY='sk_test_dummy_key',
        STRIPE_WEBHOOK_SECRET='whsec_test_secret_123',
        FRONTEND_URL='http://localhost:5173',
    )
    @patch('core.billing_views.retrieve_stripe_checkout_session')
    @patch('core.billing_views.create_stripe_checkout_session')
    def test_stripe_checkout_verify_and_signed_webhook_idempotency(
        self,
        mock_create_checkout,
        mock_retrieve_checkout,
    ):
        mock_create_checkout.return_value = {
            'session_id': 'cs_test_abc123',
            'checkout_url': 'https://checkout.stripe.com/c/pay/cs_test_abc123',
        }
        mock_retrieve_checkout.return_value = {
            'id': 'cs_test_abc123',
            'payment_status': 'paid',
            'payment_intent': 'pi_test_999',
            'payment_method_types': ['card'],
        }

        self.client.force_authenticate(self.org_admin_a)
        # Missing or false accepted_terms must be blocked before calling Stripe
        rejected_missing = self.client.post(
            reverse('org-billing-checkout'),
            {'plan_id': self.plans['standard'].pk},
            format='json',
        )
        self.assertEqual(rejected_missing.status_code, 400)
        self.assertIn('accepted_terms', rejected_missing.data)
        rejected_false = self.client.post(
            reverse('org-billing-checkout'),
            {'plan_id': self.plans['standard'].pk, 'accepted_terms': False},
            format='json',
        )
        self.assertEqual(rejected_false.status_code, 400)
        self.assertIn('accepted_terms', rejected_false.data)
        mock_create_checkout.assert_not_called()

        # Invoice request also rejects missing/false accepted_terms
        inv_rejected = self.client.post(
            reverse('org-billing-invoice'),
            {'plan_id': self.plans['standard'].pk, 'accepted_terms': False},
            format='json',
        )
        self.assertEqual(inv_rejected.status_code, 400)
        self.assertIn('accepted_terms', inv_rejected.data)

        checkout_resp = self.client.post(
            reverse('org-billing-checkout'),
            {'plan_id': self.plans['standard'].pk, 'accepted_terms': True},
            format='json',
        )
        self.assertEqual(checkout_resp.status_code, 201)
        self.assertTrue(
            SystemLog.objects.filter(activity__icontains='Accepted Terms & Privacy Policy and started Stripe checkout').exists()
        )
        invoice_number = checkout_resp.data['payment']['invoice_number']
        self.assertEqual(checkout_resp.data['checkout_url'], 'https://checkout.stripe.com/c/pay/cs_test_abc123')

        # Webhook with bad signature fails closed (403)
        webhook_payload = json.dumps({
            'type': 'checkout.session.completed',
            'data': {
                'object': mock_retrieve_checkout.return_value,
            },
        }).encode('utf-8')
        ts = str(int(time.time()))
        self.client.force_authenticate(None)
        bad_sig = self.client.post(
            reverse('stripe-webhook'),
            data=webhook_payload,
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE=f't={ts},v1=deadbeef',
        )
        self.assertEqual(bad_sig.status_code, 403)

        # Valid signed Stripe webhook activates subscription and maps Card method
        sig = hmac.new(
            b'whsec_test_secret_123',
            f'{ts}.{webhook_payload.decode("utf-8")}'.encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()
        good_webhook = self.client.post(
            reverse('stripe-webhook'),
            data=webhook_payload,
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE=f't={ts},v1={sig}',
        )
        self.assertEqual(good_webhook.status_code, 200)
        self.assertTrue(good_webhook.data['applied'])

        record = PaymentRecord.objects.get(invoice_number=invoice_number)
        self.assertEqual(record.status, PaymentRecord.Status.PAID)
        self.assertEqual(record.method, PaymentRecord.Method.STRIPE_CARD)
        self.assertEqual(record.provider_payment_id, 'pi_test_999')
        self.sub_a.refresh_from_db()
        self.assertEqual(self.sub_a.plan.code, 'standard')
        period_end_after_webhook = self.sub_a.current_period_end

        # Subsequent return-URL verify is idempotent and does not double-extend
        self.client.force_authenticate(self.org_admin_a)
        verify_resp = self.client.post(
            reverse('org-billing-checkout-verify'),
            {'invoice_number': invoice_number},
            format='json',
        )
        self.assertEqual(verify_resp.status_code, 200)
        self.assertTrue(verify_resp.data['paid'])
        self.assertTrue(verify_resp.data['already_processed'])
        self.sub_a.refresh_from_db()
        self.assertEqual(self.sub_a.current_period_end, period_end_after_webhook)

    def test_system_admin_plan_crud_and_subscription_suspend_reactivate(self):
        self.client.force_authenticate(self.system_admin)

        create_plan = self.client.post(
            reverse('admin-billing-plans'),
            {
                'code': 'district',
                'name': 'District',
                'description': 'Multi-school district bundle',
                'price_php': '24999.00',
                'duration_days': 30,
                'max_classrooms': 60,
                'max_cameras': 180,
                'max_teachers': 300,
                'is_active': True,
                'is_public': True,
                'sort_order': 5,
            },
            format='json',
        )
        self.assertEqual(create_plan.status_code, 201)
        plan_id = create_plan.data['id']

        patch_plan = self.client.patch(
            reverse('admin-billing-plan-detail', args=[plan_id]),
            {'price_php': '22999.00'},
            format='json',
        )
        self.assertEqual(patch_plan.status_code, 200)
        self.assertEqual(patch_plan.data['price_php'], '22999.00')

        # Suspend org A then reactivate
        suspend_resp = self.client.patch(
            reverse('admin-billing-subscription-detail', args=[self.org_a.pk]),
            {'action': 'suspend', 'suspended_reason': 'Manual hold'},
            format='json',
        )
        self.assertEqual(suspend_resp.status_code, 200)
        self.assertEqual(suspend_resp.data['status'], 'suspended')
        self.assertFalse(suspend_resp.data['can_start_sessions'])

        reactivate_resp = self.client.patch(
            reverse('admin-billing-subscription-detail', args=[self.org_a.pk]),
            {'action': 'reactivate', 'plan_id': plan_id},
            format='json',
        )
        self.assertEqual(reactivate_resp.status_code, 200)
        self.assertEqual(reactivate_resp.data['status'], 'active')
        self.assertEqual(reactivate_resp.data['plan']['code'], 'district')
        self.assertTrue(reactivate_resp.data['can_start_sessions'])

    def test_admin_payment_method_filter_and_subscription_summary_totals(self):
        sub_a = ensure_organization_subscription(self.org_a)
        PaymentRecord.objects.create(
            organization=self.org_a,
            subscription=sub_a,
            plan=self.plans['starter'],
            invoice_number='INV-METH-STRIPE',
            amount_php=Decimal('2499.00'),
            method=PaymentRecord.Method.STRIPE_CARD,
            status=PaymentRecord.Status.PAID,
            paid_at=timezone.now(),
        )
        PaymentRecord.objects.create(
            organization=self.org_a,
            subscription=sub_a,
            plan=self.plans['standard'],
            invoice_number='INV-METH-PO',
            amount_php=Decimal('5999.00'),
            method=PaymentRecord.Method.INSTITUTIONAL_INVOICE,
            status=PaymentRecord.Status.PENDING,
        )
        self.client.force_authenticate(self.system_admin)

        stripe_only = self.client.get(
            reverse('admin-billing-payments'),
            {'method': 'stripe'},
        ).json()['results']
        po_only = self.client.get(
            reverse('admin-billing-payments'),
            {'method': 'institutional_invoice'},
        ).json()['results']
        subs = self.client.get(
            reverse('admin-billing-subscriptions'),
            {'status': 'at_risk'},
        ).json()

        self.assertEqual([item['invoice_number'] for item in stripe_only], ['INV-METH-STRIPE'])
        self.assertEqual([item['invoice_number'] for item in po_only], ['INV-METH-PO'])
        self.assertEqual(subs['summary']['pending_invoices'], 1)
        self.assertEqual(subs['summary']['collected_total_php'], '2499.00')
        self.assertGreaterEqual(subs['summary']['total'], 2)
