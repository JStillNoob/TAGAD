from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import (
    AcademicTerm,
    Camera,
    CameraAvailability,
    Classroom,
    ClassroomSession,
    Organization,
    Presentation,
    ScheduledOccurrence,
    ScheduleStation,
    SessionCamera,
    SlideEvent,
    Subject,
    SystemLog,
    User,
)


class EdgeStationTests(TestCase):
    password = 'EdgeStation!2026'

    def setUp(self):
        self.org_a = Organization.objects.create(organization_name='School Alpha', organization_code='ALPHA')
        self.org_b = Organization.objects.create(organization_name='School Beta', organization_code='BETA')
        self.sys_admin = User.objects.create_user(
            username='sys_station', email='sys@example.test', password=self.password,
            role=User.Role.SYSTEM_ADMIN,
        )
        self.admin_a = User.objects.create_user(
            username='admin_a', email='admin.a@example.test', password=self.password,
            role=User.Role.ORG_ADMIN, organization=self.org_a,
        )
        self.admin_b = User.objects.create_user(
            username='admin_b', email='admin.b@example.test', password=self.password,
            role=User.Role.ORG_ADMIN, organization=self.org_b,
        )
        self.teacher_a = User.objects.create_user(
            username='teacher_a', email='teacher.a@example.test', password=self.password,
            role=User.Role.TEACHER, organization=self.org_a,
        )
        self.teacher_a2 = User.objects.create_user(
            username='teacher_a2', email='teacher.a2@example.test', password=self.password,
            role=User.Role.TEACHER, organization=self.org_a,
        )
        self.teacher_b = User.objects.create_user(
            username='teacher_b', email='teacher.b@example.test', password=self.password,
            role=User.Role.TEACHER, organization=self.org_b,
        )
        self.room_a1 = Classroom.objects.create(organization=self.org_a, room_code='ROOM-201')
        self.room_a2 = Classroom.objects.create(organization=self.org_a, room_code='ROOM-202')
        self.room_b1 = Classroom.objects.create(organization=self.org_b, room_code='ROOM-201')
        self.cam_a1 = Camera.objects.create(
            classroom=self.room_a1, camera_name='Alpha Front', position='front', ip_address='192.0.2.10',
        )
        self.cam_a2 = Camera.objects.create(
            classroom=self.room_a2, camera_name='Alpha Room2 Front', position='front', ip_address='192.0.2.11',
        )
        self.cam_b1 = Camera.objects.create(
            classroom=self.room_b1, camera_name='Beta Front', position='front', ip_address='192.0.2.10',
        )
        self.subj_a1 = Subject.objects.create(
            classroom=self.room_a1, teacher=self.teacher_a, subject_code='IT-101', subject_name='Alpha IT',
        )
        self.subj_a2 = Subject.objects.create(
            classroom=self.room_a2, teacher=self.teacher_a2, subject_code='IT-102', subject_name='Alpha IT 2',
        )
        self.subj_b1 = Subject.objects.create(
            classroom=self.room_b1, teacher=self.teacher_b, subject_code='IT-101', subject_name='Beta IT',
        )

    def _active_session(self, teacher, subject, camera):
        pres = Presentation.objects.create(
            user=teacher, title=f'{subject.subject_code} Deck', file_name='deck.pdf',
            processing_status=Presentation.ProcessingStatus.READY, total_slides=1,
        )
        slide = pres.slides.create(slide_number=1, slide_title='Slide 1')
        now = timezone.now()
        session = ClassroomSession.objects.create(
            user=teacher, subject=subject, presentation=pres,
            session_date=timezone.localdate(now), started_at=now - timedelta(minutes=1),
        )
        SessionCamera.objects.create(session=session, camera=camera)
        event = SlideEvent.objects.create(session=session, slide=slide, entered_at=session.started_at)
        return session, event

    def _register_station(self, admin, name='Primary Laptop', classrooms=None, scheduled_enabled=False):
        self.client.force_login(admin)
        response = self.client.post(
            reverse('edge-station-list'),
            {
                'name': name,
                'classrooms': classrooms or [],
                'scheduled_enabled': scheduled_enabled,
            },
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def test_station_registration_rotation_revocation_and_permissions(self):
        self.client.force_login(self.teacher_a)
        self.assertEqual(self.client.get(reverse('edge-station-list')).status_code, 403)
        self.client.force_login(self.sys_admin)
        self.assertEqual(self.client.get(reverse('edge-station-list')).status_code, 403)

        created = self._register_station(self.admin_a, name='Room 201 Laptop', classrooms=[self.room_a1.pk])
        key_v1 = created['station_key']
        self.assertTrue(key_v1.startswith('tgd_'))
        self.assertEqual(created['key_prefix'], key_v1[:12])
        self.assertNotIn('key_hash', created)

        # Listing never exposes the raw key again.
        listed = self.client.get(reverse('edge-station-list')).json()['results']
        self.assertEqual(len(listed), 1)
        self.assertNotIn('station_key', listed[0])

        # Same name in same org fails, same name in another org succeeds.
        dup = self.client.post(
            reverse('edge-station-list'),
            {'name': 'room 201 laptop'},
            content_type='application/json',
        )
        self.assertEqual(dup.status_code, 400)
        self.assertIn('name', dup.json())

        created_b = self._register_station(self.admin_b, name='Room 201 Laptop')
        self.assertEqual(created_b['name'], 'Room 201 Laptop')

        # Cross-org detail/rotate/revoke returns 404.
        self.assertEqual(
            self.client.get(reverse('edge-station-detail', args=[created['id']])).status_code, 404,
        )
        self.assertEqual(
            self.client.post(reverse('edge-station-rotate-key', args=[created['id']])).status_code, 404,
        )

        # Key v1 works, then rotation invalidates v1 and activates v2.
        self.assertEqual(
            self.client.get(reverse('pipeline-work'), HTTP_X_PIPELINE_KEY=key_v1).status_code, 200,
        )
        self.client.force_login(self.admin_a)
        rotated = self.client.post(reverse('edge-station-rotate-key', args=[created['id']]))
        self.assertEqual(rotated.status_code, 200)
        key_v2 = rotated.json()['station_key']
        self.assertNotEqual(key_v1, key_v2)

        self.assertEqual(
            self.client.get(reverse('pipeline-work'), HTTP_X_PIPELINE_KEY=key_v1).status_code, 403,
        )
        self.assertEqual(
            self.client.get(reverse('pipeline-work'), HTTP_X_PIPELINE_KEY=key_v2).status_code, 200,
        )

        # Revocation disables station and rejects key v2 immediately.
        revoked = self.client.post(reverse('edge-station-revoke', args=[created['id']]))
        self.assertEqual(revoked.status_code, 200)
        self.assertFalse(revoked.json()['is_active'])
        self.assertEqual(
            self.client.get(reverse('pipeline-work'), HTTP_X_PIPELINE_KEY=key_v2).status_code, 403,
        )
        self.assertGreaterEqual(
            SystemLog.objects.filter(user=self.admin_a, activity__contains='edge station').count(), 3,
        )

    @override_settings(PIPELINE_API_KEY='')
    def test_multi_org_and_classroom_scoped_station_isolation(self):
        station_a1 = self._register_station(self.admin_a, name='Alpha Room 1', classrooms=[self.room_a1.pk])
        station_b = self._register_station(self.admin_b, name='Beta All Rooms')
        key_a1 = station_a1['station_key']
        key_b = station_b['station_key']

        sess_a1, event_a1 = self._active_session(self.teacher_a, self.subj_a1, self.cam_a1)
        sess_a2, event_a2 = self._active_session(self.teacher_a2, self.subj_a2, self.cam_a2)
        sess_b1, event_b1 = self._active_session(self.teacher_b, self.subj_b1, self.cam_b1)

        # Work discovery and probe_cameras stay strictly scoped to each station.
        work_a1 = self.client.get(reverse('pipeline-work'), HTTP_X_PIPELINE_KEY=key_a1)
        self.assertEqual(work_a1.status_code, 200)
        self.assertEqual([item['session_id'] for item in work_a1.json()['sessions']], [sess_a1.pk])
        self.assertEqual([cam['camera_id'] for cam in work_a1.json()['probe_cameras']], [self.cam_a1.pk])

        work_b = self.client.get(reverse('pipeline-work'), HTTP_X_PIPELINE_KEY=key_b)
        self.assertEqual(work_b.status_code, 200)
        self.assertEqual([item['session_id'] for item in work_b.json()['sessions']], [sess_b1.pk])
        self.assertEqual([cam['camera_id'] for cam in work_b.json()['probe_cameras']], [self.cam_b1.pk])

        # Station A1 cannot heartbeat, ingest, inspect context, or report availability for Room A2 or Org B.
        for forbidden_session, forbidden_event, forbidden_cam in (
            (sess_a2, event_a2, self.cam_a2),
            (sess_b1, event_b1, self.cam_b1),
        ):
            self.assertEqual(
                self.client.get(
                    reverse('pipeline-session-context', args=[forbidden_session.pk]),
                    HTTP_X_PIPELINE_KEY=key_a1,
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    reverse('pipeline-camera-heartbeat'),
                    {
                        'session_id': forbidden_session.pk,
                        'camera_id': forbidden_cam.pk,
                        'state': 'starting',
                        'source_type': 'live',
                        'pipeline_version': 'edge-1',
                    },
                    content_type='application/json',
                    HTTP_X_PIPELINE_KEY=key_a1,
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    reverse('engagement-ingestion'),
                    {
                        'schema_version': 2,
                        'ingestion_id': str(uuid4()),
                        'pipeline_version': 'edge-1',
                        'session_id': forbidden_session.pk,
                        'slide_event_id': forbidden_event.pk,
                        'camera_id': forbidden_cam.pk,
                        'captured_at': timezone.now().isoformat(),
                        'counts': {'engaged': 1, 'attentive': 0, 'confused': 0, 'bored': 0, 'disengaged': 0},
                        'total_detected': 1,
                        'unclassified_count': 0,
                        'average_confidence': '85.00',
                    },
                    content_type='application/json',
                    HTTP_X_PIPELINE_KEY=key_a1,
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    reverse('pipeline-camera-availability'),
                    {'cameras': [{'camera_id': forbidden_cam.pk, 'state': 'available'}]},
                    content_type='application/json',
                    HTTP_X_PIPELINE_KEY=key_a1,
                ).status_code,
                403,
            )

        # Station A1 succeeds on its own session and camera.
        ok_hb = self.client.post(
            reverse('pipeline-camera-heartbeat'),
            {
                'session_id': sess_a1.pk,
                'camera_id': self.cam_a1.pk,
                'state': 'starting',
                'source_type': 'live',
                'pipeline_version': 'edge-1',
            },
            content_type='application/json',
            HTTP_X_PIPELINE_KEY=key_a1,
        )
        self.assertEqual(ok_hb.status_code, 201)

    @override_settings(ALLOW_DIRECT_CAMERA_PROBE=False, PIPELINE_API_KEY='')
    def test_edge_reported_camera_availability_and_offline_station_state(self):
        cam_a1_left = Camera.objects.create(
            classroom=self.room_a1, camera_name='Alpha Left', position='left', ip_address='192.0.2.12',
        )
        cam_a1_right = Camera.objects.create(
            classroom=self.room_a1, camera_name='Alpha Right', position='right', ip_address=None,
        )
        station = self._register_station(self.admin_a, name='Edge Probe Laptop', classrooms=[self.room_a1.pk])
        key = station['station_key']

        # Before the station checks in, keyed room reports station_offline (and uninitialized for null IP) with zero server sockets.
        self.client.force_login(self.teacher_a)
        with patch('core.session_views.socket.create_connection') as direct_socket:
            before = self.client.post(
                reverse('session-camera-availability'),
                {'camera_ids': [self.cam_a1.pk, cam_a1_left.pk, cam_a1_right.pk]},
                content_type='application/json',
            )
        direct_socket.assert_not_called()
        self.assertEqual(before.status_code, 200)
        self.assertEqual(
            {item['camera_id']: item['state'] for item in before.json()['cameras']},
            {
                self.cam_a1.pk: 'station_offline',
                cam_a1_left.pk: 'station_offline',
                cam_a1_right.pk: 'uninitialized',
            },
        )

        # Edge station pushes reachability report over HTTP.
        reported = self.client.post(
            reverse('pipeline-camera-availability'),
            {
                'cameras': [
                    {'camera_id': self.cam_a1.pk, 'state': 'available'},
                    {'camera_id': cam_a1_left.pk, 'state': 'offline'},
                ],
            },
            content_type='application/json',
            HTTP_X_PIPELINE_KEY=key,
        )
        self.assertEqual(reported.status_code, 204)

        with patch('core.session_views.socket.create_connection') as direct_socket:
            after = self.client.post(
                reverse('session-camera-availability'),
                {'camera_ids': [self.cam_a1.pk, cam_a1_left.pk, cam_a1_right.pk]},
                content_type='application/json',
            )
        direct_socket.assert_not_called()
        self.assertEqual(
            {item['camera_id']: item['state'] for item in after.json()['cameras']},
            {
                self.cam_a1.pk: 'available',
                cam_a1_left.pk: 'offline',
                cam_a1_right.pk: 'uninitialized',
            },
        )

        # Stale reports fall back to station_offline when station stops checking in.
        stale_time = timezone.now() - timedelta(minutes=5)
        CameraAvailability.objects.update(checked_at=stale_time)
        ScheduleStation.objects.filter(pk=station['id']).update(last_seen_at=stale_time)
        with patch('core.session_views.socket.create_connection') as direct_socket:
            stale = self.client.post(
                reverse('session-camera-availability'),
                {'camera_ids': [self.cam_a1.pk]},
                content_type='application/json',
            )
        direct_socket.assert_not_called()
        self.assertEqual(stale.json()['cameras'], [{'camera_id': self.cam_a1.pk, 'state': 'station_offline'}])

    @override_settings(TAGAD_RECORD_SESSIONS=False, PIPELINE_API_KEY='')
    def test_two_organizations_enable_scheduled_stations_independently(self):
        now = timezone.now().replace(microsecond=0)
        today = timezone.localtime(now).date()
        for org, admin, teacher, room, subject in (
            (self.org_a, self.admin_a, self.teacher_a, self.room_a1, self.subj_a1),
            (self.org_b, self.admin_b, self.teacher_b, self.room_b1, self.subj_b1),
        ):
            term = AcademicTerm.objects.create(
                organization=org, academic_year='2026-2027', name='Sem 1',
                start_date=today, end_date=today + timedelta(days=7),
                status=AcademicTerm.Status.ACTIVE,
            )
            subject.academic_term = term
            subject.section = 'A'
            subject.save(update_fields=['academic_term', 'section'])
            ScheduledOccurrence.objects.create(
                subject=subject, local_date=today,
                starts_at=now - timedelta(minutes=5), ends_at=now + timedelta(minutes=25),
            )
            station = self._register_station(admin, name='Scheduled Station')
            self.client.force_login(admin)
            enabled = self.client.post(reverse('schedule-pilot'))
            self.assertEqual(enabled.status_code, 200, enabled.content)
            # Each station reports its own independent controller idle signal.
            signal = self.client.post(
                reverse('pipeline-station-signal'),
                {'component': 'controller', 'generation': 0, 'idle': True},
                content_type='application/json',
                HTTP_X_PIPELINE_KEY=station['station_key'],
            )
            self.assertEqual(signal.status_code, 204)

        self.assertEqual(ScheduleStation.objects.filter(scheduled_enabled=True).count(), 2)
