from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.edge_stations import generate_station_key
from core.models import (
    Camera,
    Classroom,
    Organization,
    OrganizationSubscription,
    ScheduleStation,
    SubscriptionPlan,
    SystemLog,
)


User = get_user_model()


class ITAdminRoleTests(TestCase):
    def setUp(self):
        self.password = 'TagadPass123!'
        self.org_a = Organization.objects.create(
            organization_name='Alpha College',
            organization_code='ALPHA',
        )
        self.org_b = Organization.objects.create(
            organization_name='Beta College',
            organization_code='BETA',
        )
        self.org_admin = User.objects.create_user(
            username='alpha.admin',
            email='admin@alpha.edu',
            password=self.password,
            first_name='Alpha',
            last_name='Admin',
            role=User.Role.ORG_ADMIN,
            organization=self.org_a,
        )
        self.it_admin = User.objects.create_user(
            username='alpha.it',
            email='it@alpha.edu',
            password=self.password,
            first_name='Alex',
            last_name='Tech',
            role=User.Role.IT_ADMIN,
            organization=self.org_a,
        )
        self.teacher_a = User.objects.create_user(
            username='alpha.teacher',
            email='teacher@alpha.edu',
            password=self.password,
            first_name='Tina',
            last_name='Teacher',
            role=User.Role.TEACHER,
            organization=self.org_a,
        )
        self.room_a = Classroom.objects.create(
            organization=self.org_a,
            room_code='PS-204',
            building='Science Building',
            capacity=40,
        )
        self.room_b = Classroom.objects.create(
            organization=self.org_b,
            room_code='B-101',
            building='Beta Hall',
            capacity=35,
        )
        self.camera_a = Camera.objects.create(
            classroom=self.room_a,
            camera_name='PS-204 Front Camera',
            ip_address='192.168.0.60',
            position=Camera.Position.FRONT,
            status=Camera.Status.ACTIVE,
        )
        self.camera_b = Camera.objects.create(
            classroom=self.room_b,
            camera_name='B-101 Front Camera',
            ip_address='192.168.1.60',
            position=Camera.Position.FRONT,
            status=Camera.Status.ACTIVE,
        )
        _, key_prefix, key_hash = generate_station_key()
        self.station_b = ScheduleStation.objects.create(
            organization=self.org_b,
            name='Beta Station',
            is_active=True,
            key_prefix=key_prefix,
            key_hash=key_hash,
        )
        self.station_b.classrooms.set([self.room_b])

    def test_org_admin_can_create_and_manage_it_admin_without_consuming_teacher_quota(self):
        plan = SubscriptionPlan.objects.create(
            code='starter-limit-1',
            name='Starter 1 Teacher',
            price_php=Decimal('1000.00'),
            max_teachers=1,
            max_classrooms=10,
            max_cameras=30,
        )
        OrganizationSubscription.objects.create(
            organization=self.org_a,
            plan=plan,
            status=OrganizationSubscription.Status.ACTIVE,
            current_period_end=timezone.now() + timedelta(days=30),
        )
        self.client.force_login(self.org_admin)

        # Teacher quota is already full (self.teacher_a == 1 of 1), so another teacher is blocked.
        blocked_teacher = self.client.post(
            reverse('user-list'),
            {
                'username': 'second.teacher',
                'email': 'second.teacher@alpha.edu',
                'first_name': 'Second',
                'last_name': 'Teacher',
                'role': User.Role.TEACHER,
                'status': User.Status.ACTIVE,
                'password': self.password,
            },
            content_type='application/json',
        )
        self.assertEqual(blocked_teacher.status_code, 400)

        # Creating an IT Administrator still succeeds because it does not consume max_teachers.
        created_it = self.client.post(
            reverse('user-list'),
            {
                'username': 'second.it',
                'email': 'second.it@alpha.edu',
                'first_name': 'Sam',
                'last_name': 'IT',
                'role': User.Role.IT_ADMIN,
                'status': User.Status.ACTIVE,
                'password': self.password,
            },
            content_type='application/json',
        )
        self.assertEqual(created_it.status_code, 201)
        self.assertEqual(created_it.json()['role'], User.Role.IT_ADMIN)
        self.assertEqual(created_it.json()['organization'], self.org_a.pk)

        filtered = self.client.get(reverse('user-list'), {'role': User.Role.IT_ADMIN})
        self.assertEqual(filtered.status_code, 200)
        usernames = {item['username'] for item in filtered.json()['results']}
        self.assertEqual(usernames, {'alpha.it', 'second.it'})

    def test_it_admin_can_manage_classrooms_cameras_quick_setup_and_edge_stations(self):
        self.client.force_login(self.it_admin)

        # Create classroom
        created_room = self.client.post(
            reverse('classroom-list'),
            {
                'organization': self.org_a.pk,
                'room_code': 'PS-305',
                'building': 'Main',
                'capacity': 30,
            },
            content_type='application/json',
        )
        self.assertEqual(created_room.status_code, 201)
        room_id = created_room.json()['id']

        # Create camera in classroom
        created_camera = self.client.post(
            reverse('camera-list'),
            {
                'classroom': room_id,
                'camera_name': 'PS-305 Left Camera',
                'ip_address': '192.168.0.61',
                'position': Camera.Position.LEFT,
                'status': Camera.Status.ACTIVE,
            },
            content_type='application/json',
        )
        self.assertEqual(created_camera.status_code, 201)

        # Quick setup without subject succeeds
        quick_ok = self.client.post(
            reverse('class-management-quick-setup'),
            {
                'classroom_id': room_id,
                'cameras': [
                    {
                        'position': Camera.Position.RIGHT,
                        'camera_name': 'PS-305 Right Camera',
                        'ip_address': '192.168.0.62',
                    },
                ],
                'subject': None,
            },
            content_type='application/json',
        )
        self.assertEqual(quick_ok.status_code, 201)

        # Quick setup with a subject is forbidden for IT Admin
        quick_blocked = self.client.post(
            reverse('class-management-quick-setup'),
            {
                'classroom_id': room_id,
                'cameras': [
                    {
                        'position': Camera.Position.FRONT,
                        'camera_name': 'PS-305 Front Camera',
                        'ip_address': '192.168.0.63',
                    },
                ],
                'subject': {
                    'subject_code': 'IT-101',
                    'subject_name': 'Intro to IT',
                    'teacher': self.teacher_a.pk,
                },
            },
            content_type='application/json',
        )
        self.assertEqual(quick_blocked.status_code, 403)

        # Register, rotate key, and revoke an Edge Station
        created_station = self.client.post(
            reverse('edge-station-list'),
            {'name': 'PS-305 Station', 'classrooms': [room_id]},
            content_type='application/json',
        )
        self.assertEqual(created_station.status_code, 201)
        station_id = created_station.json()['id']
        self.assertTrue(created_station.json()['station_key'].startswith('tgd_'))

        rotated = self.client.post(reverse('edge-station-rotate-key', args=[station_id]))
        self.assertEqual(rotated.status_code, 200)
        self.assertTrue(rotated.json()['station_key'].startswith('tgd_'))

        revoked = self.client.post(reverse('edge-station-revoke', args=[station_id]))
        self.assertEqual(revoked.status_code, 200)
        self.assertFalse(revoked.json()['is_active'])

    def test_it_admin_dashboard_logs_search_and_configuration_lookup(self):
        _, key_prefix, key_hash = generate_station_key()
        station = ScheduleStation.objects.create(
            organization=self.org_a,
            name='Alpha Station',
            is_active=True,
            key_prefix=key_prefix,
            key_hash=key_hash,
            last_seen_at=timezone.now(),
        )
        station.classrooms.set([self.room_a])
        SystemLog.objects.create(
            user=self.it_admin,
            activity='Updated camera IP for PS-204',
        )

        self.client.force_login(self.it_admin)

        dash = self.client.get(reverse('dashboard-summary'))
        self.assertEqual(dash.status_code, 200)
        it_summary = dash.json()['it_summary']
        self.assertEqual(it_summary['classrooms'], 1)
        self.assertEqual(it_summary['rooms_with_cameras'], 1)
        self.assertEqual(it_summary['cameras'], 1)
        self.assertEqual(it_summary['cameras_with_ip'], 1)
        self.assertEqual(it_summary['edge_stations'], 1)
        self.assertEqual(it_summary['edge_stations_online'], 1)

        logs = self.client.get(reverse('system-log-list'))
        self.assertEqual(logs.status_code, 200)
        self.assertEqual(len(logs.json()['results']), 1)

        search = self.client.get(reverse('global-search'), {'q': 'PS-204'})
        self.assertEqual(search.status_code, 200)
        results = search.json()['results']
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['type'], 'classroom')
        self.assertEqual(results[0]['title'], 'PS-204')

        classrooms_lookup = self.client.get(reverse('configuration-options'), {'kind': 'classrooms'})
        self.assertEqual(classrooms_lookup.status_code, 200)
        self.assertEqual([item['id'] for item in classrooms_lookup.json()['results']], [self.room_a.pk])

        self.assertEqual(
            self.client.get(reverse('configuration-options'), {'kind': 'teachers'}).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('configuration-options'), {'kind': 'organizations'}).status_code,
            403,
        )

    def test_it_admin_is_blocked_from_academic_teaching_billing_and_user_endpoints(self):
        self.client.force_login(self.it_admin)

        forbidden_urls = [
            reverse('subject-list'),
            reverse('academic-term-list'),
            reverse('my-schedule'),
            reverse('session-list'),
            reverse('session-options'),
            reverse('presentation-list'),
            reverse('analytics-session-list'),
            reverse('report-list-create'),
            reverse('org-billing-overview'),
            reverse('user-list'),
            reverse('organization-list'),
        ]
        for url in forbidden_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 403)

    def test_it_admin_is_strictly_isolated_to_own_organization(self):
        self.client.force_login(self.it_admin)

        rooms = self.client.get(reverse('classroom-list')).json()['results']
        self.assertEqual([item['id'] for item in rooms], [self.room_a.pk])

        cameras = self.client.get(reverse('camera-list')).json()['results']
        self.assertEqual([item['id'] for item in cameras], [self.camera_a.pk])

        stations = self.client.get(reverse('edge-station-list')).json()['results']
        self.assertEqual(stations, [])

        self.assertEqual(self.client.get(reverse('classroom-detail', args=[self.room_b.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('camera-detail', args=[self.camera_b.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('edge-station-detail', args=[self.station_b.pk])).status_code, 404)

        cross_org_station = self.client.post(
            reverse('edge-station-list'),
            {'name': 'Rogue Station', 'classrooms': [self.room_b.pk]},
            content_type='application/json',
        )
        self.assertEqual(cross_org_station.status_code, 400)
