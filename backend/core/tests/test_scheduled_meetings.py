from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.db import close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from ..models import (
    AcademicTerm, Camera, Classroom, ClassroomSession, Presentation, ScheduledOccurrence, ScheduleStation, Subject,
)
from .test_lesson_continuation import LessonFixtures


class PilotFixtures(LessonFixtures):
    def setUp(self):
        super().setUp()
        config = override_settings(SCHEDULED_STATION_ENABLED=True, TAGAD_RECORD_SESSIONS=True)
        config.enable()
        self.addCleanup(config.disable)
        self.clock = timezone.now().replace(microsecond=0)
        local = timezone.localtime(self.clock).date()
        term = AcademicTerm.objects.create(
            organization=self.organization, name='Term 1', academic_year='Pilot', status=AcademicTerm.Status.ACTIVE,
            start_date=local, end_date=local + timedelta(days=7),
        )
        self.subject.academic_term = term
        self.subject.section = 'A'
        self.subject.save(update_fields=['academic_term', 'section'])
        self.first = self.slot(-5, 20)
        self.later = self.slot(20, 45)
        self.camera = Camera.objects.create(classroom=self.classroom, camera_name='Front', position='front', ip_address='192.0.2.21')
        self.headers = {'HTTP_X_PIPELINE_KEY': 'lesson-key'}
        self.client.force_login(self.admin)
        self.assertEqual(self.post('schedule-pilot').status_code, 200)
        self.station = ScheduleStation.objects.get(organization=self.organization)
        self.client.force_login(self.teacher)
        self.acknowledge(idle=True)

    def slot(self, start, end):
        at = self.clock + timedelta(minutes=start)
        return ScheduledOccurrence.objects.create(
            subject=self.subject, local_date=timezone.localtime(at).date(), starts_at=at,
            ends_at=self.clock + timedelta(minutes=end),
        )

    def signal(self, component, generation, idle):
        return self.client.post(reverse('pipeline-station-signal'), {
            'component': component, 'generation': generation, 'idle': idle,
        }, content_type='application/json', **self.headers)

    def acknowledge(self, *, idle):
        self.station.refresh_from_db()
        for component in ('controller', 'recorder'):
            self.assertEqual(self.signal(component, self.station.generation, idle).status_code, 204)

    def work(self, *, station=True):
        query = {'station': '1'} if station else {}
        return self.client.get(reverse('pipeline-work'), query, **self.headers).json()

    def selected(self, occurrence=None):
        return {'subject': self.subject.pk, 'presentation': self.presentation.pk,
                'cameras': [self.camera.pk], 'occurrence': (occurrence or self.first).pk}

    def peer_selection(self, slot, *, different_room=False):
        room, camera = self.classroom, self.camera
        if different_room:
            room = Classroom.objects.create(organization=self.organization, room_code='PEER-ROOM')
            camera = Camera.objects.create(classroom=room, camera_name='Peer camera', position='front', ip_address='192.0.2.22')
        subject = Subject.objects.create(
            classroom=room, teacher=self.peer, subject_code='MATH', subject_name='Math',
            section='B', academic_term=self.subject.academic_term,
        )
        occurrence = ScheduledOccurrence.objects.create(
            subject=subject, local_date=slot.local_date, starts_at=slot.starts_at, ends_at=slot.ends_at,
        )
        deck = Presentation.objects.create(user=self.peer, title='Math', processing_status=Presentation.ProcessingStatus.READY)
        return {'subject': subject.pk, 'presentation': deck.pk, 'cameras': [camera.pk], 'occurrence': occurrence.pk}

    def process_ready(self, session_id):
        self.acknowledge(idle=False)
        for state in ('starting', 'online'):
            response = self.client.post(reverse('pipeline-camera-heartbeat'), {
                'session_id': session_id, 'camera_id': self.camera.pk, 'state': state,
                'source_type': 'live', 'pipeline_version': 't4-test',
            }, content_type='application/json', **self.headers)
            self.assertIn(response.status_code, (200, 201), response.content)


class ScheduledMeetingsTests(PilotFixtures, TestCase):
    def test_prepare_retries_owner_checks_and_cannot_bypass_scheduled_start(self):
        request = self.selected()
        self.assertEqual(self.post('session-list', request).json()['code'], 'schedule_required')
        self.assertEqual(self.post('session-prepare', {k: v for k, v in request.items() if k != 'occurrence'}).json()['code'], 'schedule_required')
        self.assertEqual(self.post('session-prepare', self.selected(self.later)).json()['code'], 'too_early')
        self.assertIn('cameras', self.post('session-prepare', {**request, 'cameras': []}).json())
        peer = Client()
        peer.force_login(self.peer)
        self.assertEqual(self.post('session-prepare', request, client=peer).status_code, 400)
        first = self.post('session-prepare', request)
        self.assertEqual(first.status_code, 201, first.content)
        second = self.post('session-prepare', request)
        self.assertEqual(second.json()['id'], first.json()['id'])
        self.assertEqual(self.work(station=False)['sessions'], [])
        self.assertFalse(self.work()['sessions'][0]['active'])
        self.acknowledge(idle=False)
        self.assertEqual(self.post('session-start', pk=first.json()['id']).status_code, 400)

    def test_overrun_handoff_and_resuming_slide_wait_for_both_workers(self):
        prepared = self.post('session-prepare', self.selected())
        self.assertEqual(prepared.status_code, 201, prepared.content)
        first = ClassroomSession.objects.get(pk=prepared.json()['id'])
        self.process_ready(first.pk)
        self.assertEqual(self.post('session-start', pk=first.pk).status_code, 200)
        self.assertTrue(self.work()['sessions'][0]['active'])
        self.assertEqual(self.post('session-enter-slide', {'slide': self.slides[11].pk}, first.pk).status_code, 201)
        clock = self.later.starts_at + timedelta(minutes=1)
        next_class = self.peer_selection(self.later)
        peer = Client()
        peer.force_login(self.peer)
        with patch('core.scheduled_sessions.timezone.now', return_value=clock):
            blocked = self.post('session-prepare', next_class, client=peer)
            self.assertEqual(blocked.json()['code'], 'room_in_use')
            self.assertEqual(self.end(first).status_code, 200)
            self.assertEqual(self.work()['sessions'], [])
            data = self.continuation_data(first, occurrence=self.later.pk, cameras=[self.camera.pk])
            self.station.refresh_from_db()
            generation = self.station.generation
            self.signal('controller', generation, idle=True)
            self.signal('recorder', generation - 1, idle=True)
            blocked = self.post('lesson-continue', data, first.lesson_id)
            self.assertEqual(blocked.json()['code'], 'station_unavailable')
            self.signal('recorder', generation, idle=False)
            blocked = self.post('lesson-continue', data, first.lesson_id)
            self.assertEqual(blocked.json()['code'], 'station_finishing')
            self.signal('recorder', generation, idle=True)
            second = self.post('lesson-continue', data, first.lesson_id)
            self.assertEqual(second.status_code, 201, second.content)
            self.assertNotEqual(second.json()['id'], first.pk)
            self.assertEqual(second.json()['occurrence'], self.later.pk)
            self.assertEqual(second.json()['current_slide'], self.slides[11].pk)
            self.process_ready(second.json()['id'])
            resumed = self.post('session-start', {'expected_revision': second.json()['lesson']['revision']}, second.json()['id'])
            self.assertEqual(resumed.status_code, 200, resumed.content)

    def test_early_start_and_expiry_use_slot_boundaries(self):
        with patch('core.scheduled_sessions.timezone.now', return_value=self.first.starts_at - timedelta(minutes=5)):
            self.acknowledge(idle=True)
            response = self.post('session-prepare', self.selected())
            self.assertEqual(response.status_code, 201, response.content)
            pk = response.json()['id']
            self.process_ready(pk)
            self.assertEqual(self.post('session-start', pk=pk).json()['code'], 'outside_slot')
        with patch('core.scheduled_sessions.timezone.now', return_value=self.first.ends_at):
            self.assertEqual(self.post('session-start', pk=pk).status_code, 404)
            self.assertFalse(ClassroomSession.objects.filter(pk=pk).exists())

    def test_reserved_date_cannot_be_cancelled(self):
        upcoming = self.slot(5, 20)
        self.assertEqual(self.post('session-prepare', self.selected(upcoming)).status_code, 201)
        self.client.force_login(self.admin)
        url = reverse('term-schedule-cancel', args=[self.subject.academic_term_id, upcoming.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 400)
        self.assertIn('preparation', response.json()['detail'])

    def test_idle_signals_from_before_cancel_do_not_release_the_station(self):
        response = self.post('session-prepare', self.selected())
        self.assertEqual(response.status_code, 201, response.content)
        self.acknowledge(idle=True)
        self.assertEqual(self.client.delete(reverse('session-preparation-cancel', args=[response.json()['id']])).status_code, 204)
        self.assertEqual(self.post('session-prepare', self.selected()).json()['code'], 'station_finishing')
        self.acknowledge(idle=True)
        self.assertEqual(self.post('session-prepare', self.selected()).status_code, 201)


class ScheduledMeetingRaceTests(PilotFixtures, TransactionTestCase):
    @skipUnlessDBFeature('has_select_for_update')
    def test_same_teacher_two_tabs_create_one_reservation(self):
        barrier = Barrier(2)

        def prepare(_):
            close_old_connections()
            try:
                client = Client()
                client.force_login(self.teacher)
                barrier.wait(timeout=10)
                return self.post('session-prepare', self.selected(), client=client).json()['id']
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            ids = list(pool.map(prepare, range(2)))
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(ClassroomSession.objects.count(), 1)

    @skipUnlessDBFeature('has_select_for_update')
    def test_two_teachers_in_different_rooms_cannot_take_the_same_station(self):
        candidates = [(self.teacher, self.selected()), (self.peer, self.peer_selection(self.first, different_room=True))]
        barrier = Barrier(2)

        def prepare(candidate):
            teacher, data = candidate
            close_old_connections()
            try:
                client = Client()
                client.force_login(teacher)
                barrier.wait(timeout=10)
                return self.post('session-prepare', data, client=client).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(prepare, candidates))
        self.assertEqual(sorted(results), [201, 409])
        self.assertEqual(ClassroomSession.objects.count(), 1)
