from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch

from asgiref.sync import sync_to_async
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.core.cache import cache
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import (
    Camera, CameraWorkerStatus, Classroom, ClassroomSession, EngagementAlert,
    EngagementSummary, Organization, Presentation, PresentationSlide, SessionCamera,
    SlideEvent, Subject, User,
)
from core.routing import websocket_urlpatterns
from core.engagement_pipeline import ingest_engagement


def create_context(prefix='pipeline'):
    organization = Organization.objects.create(
        organization_name=f'{prefix} School', organization_code=prefix.upper(),
    )
    teacher = User.objects.create_user(
        username=f'{prefix}.teacher', organization=organization, role=User.Role.TEACHER,
    )
    classroom = Classroom.objects.create(organization=organization, room_code=f'{prefix}-101')
    subject = Subject.objects.create(
        classroom=classroom, teacher=teacher,
        subject_code=f'{prefix}-IT', subject_name='Pipeline Testing',
    )
    presentation = Presentation.objects.create(
        user=teacher, title='Pipeline Slides', file_name='pipeline.pdf',
        processing_status=Presentation.ProcessingStatus.READY, total_slides=2,
    )
    first = PresentationSlide.objects.create(
        presentation=presentation, slide_number=1, slide_title='First',
    )
    second = PresentationSlide.objects.create(
        presentation=presentation, slide_number=2, slide_title='Second',
    )
    session = ClassroomSession.objects.create(
        user=teacher, subject=subject, presentation=presentation,
        session_date=timezone.localdate(), started_at=timezone.now(),
    )
    event = SlideEvent.objects.create(session=session, slide=first, entered_at=session.started_at)
    return organization, teacher, session, event, second


@override_settings(PIPELINE_API_KEY='pipeline-test-key', ENGAGEMENT_ALERT_CONSECUTIVE_WINDOWS=3)
class EngagementIngestionTests(TestCase):
    def setUp(self):
        _, self.teacher, self.session, self.event, self.second_slide = create_context()
        self.url = reverse('engagement-ingestion')

    def payload(self, **overrides):
        data = {
            'schema_version': 1,
            'ingestion_id': str(uuid4()),
            'pipeline_version': 'test-pipeline-1',
            'session_id': self.session.pk,
            'slide_event_id': self.event.pk,
            'captured_at': timezone.now().isoformat(),
            'counts': {'engaged': 18, 'attentive': 6, 'confused': 2, 'bored': 1, 'disengaged': 3},
            'total_detected': 32,
            'unclassified_count': 2,
            'average_confidence': '86.50',
        }
        data.update(overrides)
        return data

    def submit(self, payload=None, key='pipeline-test-key'):
        return self.client.post(
            self.url, payload or self.payload(), content_type='application/json',
            HTTP_X_PIPELINE_KEY=key,
        )

    def test_valid_payload_is_stored_and_serialized(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201)
        summary = EngagementSummary.objects.get()
        self.assertEqual(summary.total_detected, 32)
        self.assertEqual(summary.unclassified_count, 2)
        self.assertEqual(summary.pipeline_version, 'test-pipeline-1')
        self.assertEqual(response.json()['distribution']['engaged'], 60.0)

    def test_stage_diagnostics_are_stored_without_changing_official_counts(self):
        diagnostics = {
            'schema_version': 1,
            'raw_state_counts': {
                'engaged': 8, 'confused': 2, 'bored': 1,
                'looking_away': 1, 'drowsy': 0,
            },
            'attention_counts': {
                'higher_attention': 3, 'lower_attention': 2, 'not_ready': 7,
            },
            'attention_ready_tracks': 2,
            'state_confidence': {
                'kind': 'probability', 'samples': 12, 'average': 0.81,
            },
            'attention_confidence': {
                'kind': 'decision_margin', 'samples': 5, 'average': 0.64,
            },
            'track_expirations': 1,
            'frame': 'must-not-be-stored',
            'track_id': 99,
        }

        response = self.submit(self.payload(diagnostics=diagnostics))

        self.assertEqual(response.status_code, 201)
        summary = EngagementSummary.objects.get()
        self.assertNotIn('frame', summary.diagnostics)
        self.assertNotIn('track_id', summary.diagnostics)
        self.assertEqual(summary.diagnostics['raw_state_counts']['engaged'], 8)
        self.assertEqual(summary.engaged_count, 18)
        self.assertEqual(response.json()['distribution']['engaged'], 60.0)

    def test_invalid_diagnostics_are_rejected(self):
        diagnostics = {
            'schema_version': 1,
            'raw_state_counts': {
                'engaged': 1, 'confused': 0, 'bored': 0,
                'looking_away': 0, 'drowsy': 0,
            },
            'attention_counts': {
                'higher_attention': 0, 'lower_attention': 0, 'not_ready': 0,
            },
            'attention_ready_tracks': 0,
            'state_confidence': {
                'kind': 'probability', 'samples': 1, 'average': 0.8,
            },
            'attention_confidence': {
                'kind': 'decision_margin', 'samples': 0, 'average': None,
            },
            'track_expirations': 0,
        }

        response = self.submit(self.payload(diagnostics=diagnostics))

        self.assertEqual(response.status_code, 400)
        self.assertFalse(EngagementSummary.objects.exists())

    def test_key_and_configuration_are_required(self):
        self.assertEqual(self.submit(key='wrong').status_code, 403)
        with override_settings(PIPELINE_API_KEY=''):
            self.assertEqual(self.submit().status_code, 503)
        self.assertFalse(EngagementSummary.objects.exists())

    def test_pipeline_context_follows_slide_changes_and_session_end(self):
        context_url = reverse('pipeline-session-context', args=[self.session.pk])
        headers = {'HTTP_X_PIPELINE_KEY': 'pipeline-test-key'}

        first = self.client.get(context_url, **headers)
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.json()['active'])
        self.assertEqual(first.json()['slide_event_id'], self.event.pk)

        second_event = SlideEvent.objects.create(
            session=self.session,
            slide=self.second_slide,
            entered_at=timezone.now(),
        )
        second = self.client.get(context_url, **headers)
        self.assertEqual(second.json()['slide_event_id'], second_event.pk)

        self.session.ended_at = timezone.now()
        self.session.save(update_fields=['ended_at'])
        completed = self.client.get(context_url, **headers)
        self.assertFalse(completed.json()['active'])

    def test_pipeline_context_requires_the_worker_credential(self):
        context_url = reverse('pipeline-session-context', args=[self.session.pk])
        self.assertEqual(self.client.get(context_url).status_code, 403)
        self.assertEqual(
            self.client.get(context_url, HTTP_X_PIPELINE_KEY='wrong').status_code,
            403,
        )

    def test_counts_must_match_total_and_schema_must_be_supported(self):
        mismatch = self.submit(self.payload(total_detected=99))
        unsupported = self.submit(self.payload(schema_version=3))
        self.assertEqual(mismatch.status_code, 400)
        self.assertEqual(unsupported.status_code, 400)

    def test_schema_two_accepts_each_assigned_camera(self):
        classroom = self.session.subject.classroom
        front = Camera.objects.create(
            classroom=classroom, camera_name='Front Camera', position=Camera.Position.FRONT,
        )
        left = Camera.objects.create(
            classroom=classroom, camera_name='Left Camera', position=Camera.Position.LEFT,
        )
        SessionCamera.objects.bulk_create([
            SessionCamera(session=self.session, camera=front),
            SessionCamera(session=self.session, camera=left),
        ])

        missing = self.submit(self.payload(schema_version=2))
        side = self.submit(self.payload(schema_version=2, camera_id=left.pk))
        front_response = self.submit(self.payload(schema_version=2, camera_id=front.pk))

        self.assertEqual(missing.status_code, 400)
        self.assertEqual(side.status_code, 201)
        self.assertEqual(front_response.status_code, 201)
        self.assertEqual(
            set(EngagementSummary.objects.values_list('camera_id', flat=True)),
            {front.pk, left.pk},
        )

    def test_legacy_payload_is_rejected_for_a_real_multi_camera_session(self):
        classroom = self.session.subject.classroom
        for position in (Camera.Position.FRONT, Camera.Position.LEFT):
            camera = Camera.objects.create(
                classroom=classroom,
                camera_name=f'{position.title()} Camera',
                position=position,
            )
            SessionCamera.objects.create(session=self.session, camera=camera)

        response = self.submit()

        self.assertEqual(response.status_code, 400)
        self.assertIn('attributed camera', str(response.json()))

    def test_duplicate_ingestion_is_idempotent(self):
        payload = self.payload()
        self.assertEqual(self.submit(payload).status_code, 201)
        self.assertEqual(self.submit(payload).status_code, 200)
        self.assertEqual(EngagementSummary.objects.count(), 1)

    def test_rejects_completed_mismatched_and_stale_slide_events(self):
        other = SlideEvent.objects.create(
            session=self.session, slide=self.second_slide, entered_at=timezone.now() + timedelta(seconds=1),
        )
        self.assertEqual(self.submit().status_code, 400)
        self.session.ended_at = timezone.now()
        self.session.save(update_fields=['ended_at'])
        self.assertEqual(self.submit(self.payload(slide_event_id=other.pk)).status_code, 400)

    def test_alert_requires_three_windows_and_rearms_after_recovery(self):
        high = {'engaged': 2, 'attentive': 2, 'confused': 2, 'bored': 3, 'disengaged': 21}
        for _ in range(2):
            self.assertIsNone(self.submit(self.payload(counts=high)).json()['alert'])
        self.assertIsNotNone(self.submit(self.payload(counts=high)).json()['alert'])
        self.assertIsNone(self.submit(self.payload(counts=high)).json()['alert'])
        self.assertEqual(EngagementAlert.objects.count(), 1)

        self.submit(self.payload())
        for _ in range(3):
            last = self.submit(self.payload(counts=high)).json()
        self.assertIsNotNone(last['alert'])
        self.assertEqual(EngagementAlert.objects.count(), 2)

    def test_multi_camera_single_window_does_not_trigger_consecutive_alert(self):
        classroom = self.session.subject.classroom
        cameras = [
            Camera.objects.create(
                classroom=classroom,
                camera_name=f'{position.title()} Cam',
                position=position,
            )
            for position in (Camera.Position.FRONT, Camera.Position.LEFT, Camera.Position.RIGHT)
        ]
        for cam in cameras:
            SessionCamera.objects.create(session=self.session, camera=cam)

        high = {'engaged': 1, 'attentive': 1, 'confused': 1, 'bored': 1, 'disengaged': 6}
        for cam in cameras:
            response = self.submit(self.payload(
                schema_version=2,
                camera_id=cam.pk,
                counts=high,
                total_detected=10,
                unclassified_count=0,
            ))
            self.assertEqual(response.status_code, 201)
            self.assertIsNone(response.json()['alert'])
        self.assertEqual(EngagementAlert.objects.count(), 0)

        # Two more consecutive high windows from the Front camera completes its 3-window streak.
        second = self.submit(self.payload(
            schema_version=2,
            camera_id=cameras[0].pk,
            counts=high,
            total_detected=10,
            unclassified_count=0,
        ))
        self.assertIsNone(second.json()['alert'])
        third = self.submit(self.payload(
            schema_version=2,
            camera_id=cameras[0].pk,
            counts=high,
            total_detected=10,
            unclassified_count=0,
        ))
        self.assertIsNotNone(third.json()['alert'])
        self.assertEqual(EngagementAlert.objects.count(), 1)

    @override_settings(DEBUG=True, ENABLE_PIPELINE_SIMULATOR=True)
    def test_simulator_is_owner_scoped_and_feeds_analytics(self):
        self.client.force_login(self.teacher)
        response = self.client.post(reverse('engagement-simulator', args=[self.session.pk]))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['pipeline_version'], 'simulator-1')
        analytics = self.client.get(reverse('session-analytics', args=[self.session.pk])).json()
        self.assertTrue(analytics['has_data'])

        _, other_teacher, _, _, _ = create_context('foreign')
        self.client.force_login(other_teacher)
        self.assertEqual(
            self.client.post(reverse('engagement-simulator', args=[self.session.pk])).status_code,
            404,
        )

    @override_settings(DEBUG=True, ENABLE_PIPELINE_SIMULATOR=True)
    def test_simulator_rejects_sessions_with_assigned_cameras(self):
        camera = Camera.objects.create(
            classroom=self.session.subject.classroom,
            camera_name='Front Camera',
            position=Camera.Position.FRONT,
        )
        SessionCamera.objects.create(session=self.session, camera=camera)
        self.client.force_login(self.teacher)

        response = self.client.post(
            reverse('engagement-simulator', args=[self.session.pk]),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('without assigned cameras', str(response.json()))
        self.assertFalse(EngagementSummary.objects.exists())

    def test_pipeline_and_simulator_results_cannot_mix_in_one_session(self):
        simulator_payload = self.payload(pipeline_version='simulator-1')
        self.assertEqual(self.submit(simulator_payload).status_code, 201)

        pipeline_response = self.submit()

        self.assertEqual(pipeline_response.status_code, 400)
        self.assertIn('simulated results', str(pipeline_response.json()))
        self.assertEqual(EngagementSummary.objects.count(), 1)

        other_session = create_context('pipeline-first')[2]
        other_event = other_session.slide_events.get()
        pipeline_payload = self.payload(
            session_id=other_session.pk,
            slide_event_id=other_event.pk,
        )
        self.assertEqual(self.submit(pipeline_payload).status_code, 201)
        simulated_payload = self.payload(
            session_id=other_session.pk,
            slide_event_id=other_event.pk,
            pipeline_version='simulator-1',
        )

        simulator_response = self.submit(simulated_payload)

        self.assertEqual(simulator_response.status_code, 400)
        self.assertIn('pipeline results', str(simulator_response.json()))

    @override_settings(ENABLE_PIPELINE_SIMULATOR=False)
    def test_simulator_is_hidden_when_disabled(self):
        self.client.force_login(self.teacher)
        self.assertEqual(
            self.client.post(reverse('engagement-simulator', args=[self.session.pk])).status_code,
            404,
        )


@override_settings(PIPELINE_API_KEY='pipeline-test-key', PIPELINE_HEARTBEAT_TIMEOUT_SECONDS=10)
class CameraOrchestrationApiTests(TestCase):
    def setUp(self):
        _, self.teacher, self.session, self.event, self.second_slide = create_context('orchestration')
        classroom = self.session.subject.classroom
        self.front = Camera.objects.create(
            classroom=classroom, camera_name='Center', ip_address='192.0.2.10',
            position=Camera.Position.FRONT,
        )
        self.left = Camera.objects.create(
            classroom=classroom, camera_name='Left', position=Camera.Position.LEFT,
        )
        self.right = Camera.objects.create(
            classroom=classroom, camera_name='Right', position=Camera.Position.RIGHT,
        )
        SessionCamera.objects.bulk_create([
            SessionCamera(session=self.session, camera=camera)
            for camera in (self.front, self.left, self.right)
        ])
        self.work_url = reverse('pipeline-work')
        self.heartbeat_url = reverse('pipeline-camera-heartbeat')
        self.headers = {'HTTP_X_PIPELINE_KEY': 'pipeline-test-key'}

    def heartbeat(self, camera=None, **overrides):
        camera = camera or self.front
        payload = {
            'session_id': self.session.pk,
            'camera_id': camera.pk,
            'state': CameraWorkerStatus.State.STARTING,
            'source_type': CameraWorkerStatus.SourceType.SIMULATED,
            'reason': '',
            'pipeline_version': 'test-controller-1',
            'analysis_rate': '0.00',
            'yolo_candidates': 0,
            'valid_faces': 0,
            'confirmed_students': 0,
            'unclassified_students': 0,
            'counts': {
                'engaged': 0, 'attentive': 0, 'confused': 0,
                'bored': 0, 'disengaged': 0,
            },
        }
        payload.update(overrides)
        return self.client.post(
            self.heartbeat_url, payload, content_type='application/json', **self.headers,
        )

    def test_work_discovery_requires_key_and_returns_active_session_without_sources(self):
        self.assertEqual(self.client.get(self.work_url).status_code, 403)

        response = self.client.get(self.work_url, **self.headers)

        self.assertEqual(response.status_code, 200)
        work = response.json()['sessions'][0]
        self.assertEqual(work['session_id'], self.session.pk)
        self.assertTrue(work['active'])
        self.assertIsNotNone(work['started_at'])
        self.assertEqual(work['slide_event_id'], self.event.pk)
        self.assertEqual([item['position'] for item in work['cameras']], ['front', 'left', 'right'])
        self.assertEqual(work['cameras'][0]['ip_address'], '192.0.2.10')
        self.assertNotIn('source_path', str(response.json()).lower())
        self.assertNotIn('source_url', str(response.json()).lower())
        self.assertTrue(all(camera['official_analytics'] for camera in work['cameras']))

    def test_prepared_work_is_explicitly_inactive_for_recording(self):
        self.session.started_at = None
        self.session.prepared_at = timezone.now()
        self.session.save(update_fields=['started_at', 'prepared_at'])

        work = self.client.get(self.work_url, **self.headers).json()['sessions'][0]

        self.assertFalse(work['active'])
        self.assertIsNone(work['started_at'])

    def test_work_discovery_tracks_slide_and_excludes_ended_sessions(self):
        new_event = SlideEvent.objects.create(
            session=self.session, slide=self.second_slide, entered_at=timezone.now(),
        )
        active = self.client.get(self.work_url, **self.headers).json()['sessions'][0]
        self.assertEqual(active['slide_event_id'], new_event.pk)

        self.session.ended_at = timezone.now()
        self.session.save(update_fields=['ended_at'])
        self.assertEqual(self.client.get(self.work_url, **self.headers).json()['sessions'], [])

    def test_regular_startup_heartbeats_keep_long_preparation_fresh(self):
        now = timezone.now()
        self.session.started_at = None
        self.session.prepared_at = now
        self.session.save(update_fields=['started_at', 'prepared_at'])
        self.session.slide_events.all().delete()
        self.client.force_login(self.teacher)
        for seconds in (0, 4, 8, 12, 16):
            with patch('core.engagement_views.timezone.now', return_value=now + timedelta(seconds=seconds)):
                self.assertIn(self.heartbeat().status_code, (200, 201))
            with patch('core.engagement_views.timezone.now', return_value=now + timedelta(seconds=seconds + 2)):
                response = self.client.get(reverse('session-camera-health', args=[self.session.pk]))
            front = next(camera for camera in response.json()['cameras'] if camera['camera_id'] == self.front.pk)
            self.assertEqual(front['state'], 'starting')
            self.assertNotEqual(front['reason'], 'heartbeat_stale')
        with patch('core.engagement_views.timezone.now', return_value=now + timedelta(seconds=19)):
            self.assertEqual(self.heartbeat(state='offline', reason='retry_exhausted').status_code, 200)
            self.assertEqual(self.heartbeat(state='starting').status_code, 200)
            self.assertEqual(self.heartbeat(state='online', reason='processing').status_code, 200)

    def test_heartbeat_enforces_assignment_metrics_and_state_transitions(self):
        online_first = self.heartbeat(state=CameraWorkerStatus.State.ONLINE)
        invalid_metrics = self.heartbeat(yolo_candidates=1, valid_faces=2)
        self.assertEqual(online_first.status_code, 400)
        self.assertEqual(invalid_metrics.status_code, 400)

        starting = self.heartbeat()
        online = self.heartbeat(
            state=CameraWorkerStatus.State.ONLINE,
            reason=CameraWorkerStatus.Reason.PROCESSING,
        )
        stopped = self.heartbeat(state=CameraWorkerStatus.State.STOPPED)
        invalid_restart = self.heartbeat(state=CameraWorkerStatus.State.ONLINE)

        self.assertEqual(starting.status_code, 201)
        self.assertEqual(online.status_code, 200)
        self.assertEqual(stopped.status_code, 200)
        self.assertEqual(invalid_restart.status_code, 400)

    def test_heartbeat_rejects_unassigned_camera_and_non_stopped_ended_session(self):
        other_classroom = Classroom.objects.create(
            organization=self.session.subject.classroom.organization,
            room_code='OTHER-101',
        )
        unassigned = Camera.objects.create(
            classroom=other_classroom, camera_name='Unassigned', position=Camera.Position.FRONT,
        )
        self.assertEqual(self.heartbeat(camera=unassigned).status_code, 404)

        self.session.ended_at = timezone.now()
        self.session.save(update_fields=['ended_at'])
        self.assertEqual(self.heartbeat().status_code, 400)
        self.assertEqual(
            self.heartbeat(state=CameraWorkerStatus.State.STOPPED).status_code,
            201,
        )

    def test_user_health_is_permission_scoped_and_marks_stale_workers_offline(self):
        self.assertEqual(self.heartbeat().status_code, 201)
        CameraWorkerStatus.objects.filter(
            session=self.session, camera=self.front,
        ).update(last_heartbeat=timezone.now() - timedelta(seconds=11))
        self.client.force_login(self.teacher)

        response = self.client.get(reverse('session-camera-health', args=[self.session.pk]))

        self.assertEqual(response.status_code, 200)
        front = next(item for item in response.json()['cameras'] if item['camera_id'] == self.front.pk)
        self.assertEqual(front['state'], CameraWorkerStatus.State.OFFLINE)
        self.assertEqual(front['reason'], CameraWorkerStatus.Reason.HEARTBEAT_STALE)

        _, outsider, _, _, _ = create_context('health-outsider')
        self.client.force_login(outsider)
        self.assertEqual(
            self.client.get(reverse('session-camera-health', args=[self.session.pk])).status_code,
            404,
        )

    @override_settings(CACHES={'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'camera-preview-test',
    }})
    def test_camera_preview_is_owner_only_and_expires_without_a_viewer(self):
        args = [self.session.pk, self.front.pk]
        view = reverse('session-camera-preview', args=args)
        upload = reverse('pipeline-camera-preview', args=args)
        key = f'camera-preview:{self.session.pk}:{self.front.pk}'
        self.addCleanup(cache.delete, key)
        self.assertEqual(self.client.get(view).status_code, 403)
        self.assertEqual(self.client.post(upload).status_code, 403)
        self.assertEqual(self.heartbeat(source_type='live').status_code, 201)
        self.assertEqual(self.heartbeat(source_type='live', state='online').status_code, 200)
        admin = User.objects.create_user(
            username='same-org-admin', organization=self.teacher.organization, role=User.Role.ORG_ADMIN,
        )
        self.client.force_login(admin)
        self.assertEqual(self.client.get(view).status_code, 404)
        self.assertIsNone(cache.get(key))

        self.client.force_login(self.teacher)
        missing = reverse('session-camera-preview', args=[self.session.pk, self.front.pk + 1000])
        self.assertEqual(self.client.get(missing).status_code, 404)
        self.session.started_at = None
        self.session.prepared_at = timezone.now()
        self.session.save(update_fields=['started_at', 'prepared_at'])
        waiting = self.client.get(view)
        self.assertEqual(waiting.status_code, 204)
        self.assertIn('no-store', waiting['Cache-Control'])
        work = self.client.get(self.work_url, **self.headers).json()['sessions'][0]
        lease = work['cameras'][0]['preview_lease']
        self.assertTrue(lease)
        self.assertIsNone(work['cameras'][1]['preview_lease'])
        frame = {'jpeg': '/9j//9k=', 'boxes': [
            {'left': 10, 'top': 20, 'right': 100, 'bottom': 200, 'state': 'confirmed', 'track_id': 1,
             'result': 'Attentive', 'raw_state': 'Engaged', 'state_score': 0.82, 'attention': 'LowerAttention',
             'attention_margin': 0.4, 'features': {'mean_yaw': -13.5, 'bs_jawOpen': 0.12},
             'attention_features': {f'{stat}_{name}': 0.0 for stat in ('mean', 'std')
                                    for name in ('pitch', 'yaw', 'roll', 'Gh', 'Gv')}},
        ]}
        self.addCleanup(cache.delete, f'{key}:{lease}')

        def send(**changes):
            return self.client.post(
                upload, {'lease': lease, **frame, **changes}, content_type='application/json', **self.headers,
            )

        self.assertEqual(send(jpeg='invalid').status_code, 400)
        self.assertEqual(send(boxes=[{**frame['boxes'][0], 'right': 0}]).status_code, 400)
        self.assertEqual(send(boxes=[{**frame['boxes'][0], 'features': {'mean_yaw': 'NaN'}}]).status_code, 400)
        self.assertEqual(send(lease=str(uuid4())).status_code, 204)
        self.assertEqual(self.client.get(view).status_code, 204)
        self.assertEqual(send().status_code, 204)
        response = self.client.get(view)
        self.assertEqual(response.json(), frame)
        self.assertIn('no-store', response['Cache-Control'])
        self.session.started_at = timezone.now()
        self.session.save(update_fields=['started_at'])
        self.assertEqual(self.client.get(view).json(), frame)

        self.assertEqual(self.heartbeat(source_type='live', state='reconnecting').status_code, 200)
        self.assertIsNone(cache.get(f'{key}:{lease}'))
        self.assertEqual(self.client.get(view).status_code, 204)
        self.assertEqual(send().status_code, 204)
        cache.delete(key)
        work = self.client.get(self.work_url, **self.headers).json()['sessions'][0]
        self.assertIsNone(work['cameras'][0]['preview_lease'])
        self.session.ended_at = timezone.now()
        self.session.save(update_fields=['ended_at'])
        self.assertEqual(self.client.get(view).status_code, 404)


class EngagementWebsocketPermissionTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        _, self.teacher, self.session, _, _ = create_context('socket')
        _, self.outsider, _, _, _ = create_context('outsider')

    async def test_socket_is_scoped_to_users_who_can_access_the_session(self):
        allowed = WebsocketCommunicator(
            URLRouter(websocket_urlpatterns), f'/ws/sessions/{self.session.pk}/engagement/',
        )
        allowed.scope['user'] = self.teacher
        connected, _ = await allowed.connect()
        self.assertTrue(connected)
        await allowed.disconnect()

        denied = WebsocketCommunicator(
            URLRouter(websocket_urlpatterns), f'/ws/sessions/{self.session.pk}/engagement/',
        )
        denied.scope['user'] = self.outsider
        connected, close_code = await denied.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

    async def test_ingestion_is_broadcast_to_the_authorized_session_socket(self):
        communicator = WebsocketCommunicator(
            URLRouter(websocket_urlpatterns),
            f'/ws/sessions/{self.session.pk}/engagement/',
        )
        communicator.scope['user'] = self.teacher
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        event = await sync_to_async(self.session.slide_events.get)()
        await sync_to_async(ingest_engagement)({
            'schema_version': 1,
            'ingestion_id': uuid4(),
            'pipeline_version': 'socket-test-1',
            'session_id': self.session.pk,
            'slide_event_id': event.pk,
            'captured_at': timezone.now(),
            'counts': {'engaged': 18, 'attentive': 6, 'confused': 2, 'bored': 1, 'disengaged': 3},
            'total_detected': 32,
            'unclassified_count': 2,
            'average_confidence': Decimal('86.50'),
        })
        message = await communicator.receive_json_from(timeout=1)
        self.assertEqual(message['type'], 'engagement.summary')
        self.assertEqual(message['data']['pipeline_version'], 'socket-test-1')
        await communicator.disconnect()
