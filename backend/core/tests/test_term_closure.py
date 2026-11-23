import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from threading import Barrier
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pymupdf
from django.core.files.storage import default_storage
from django.db import close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from ..models import AcademicTerm, ClassSchedule, ClassroomSession, Organization, Report, ScheduledOccurrence, User
from .test_scheduled_meetings import PilotFixtures


class TermClosureTests(PilotFixtures, TestCase):
    def setUp(self):
        super().setUp()
        self.term = self.subject.academic_term

    def start_planned(self):
        prepared = self.post('session-prepare', self.selected())
        self.assertEqual(prepared.status_code, 201, prepared.content)
        pk = prepared.json()['id']
        self.process_ready(pk)
        self.assertEqual(self.post('session-start', pk=pk).status_code, 200)
        return ClassroomSession.objects.get(pk=pk)

    def close_term(self):
        self.client.force_login(self.admin)
        response = self.post('academic-term-close', pk=self.term.pk)
        self.client.force_login(self.teacher)
        return response

    def export(self, meeting, report_type):
        response = self.post('report-list-create', {'session': meeting.pk, 'report_type': report_type})
        self.assertEqual(response.status_code, 201, response.content)
        report = Report.objects.get(pk=response.json()['id'])
        with default_storage.open(report.report_path, 'rb') as file:
            return file.read(), response.json()

    def test_closing_does_not_stop_live_meeting_or_break_saved_progress_and_exports(self):
        meeting = self.start_planned()
        self.assertEqual(self.post('session-enter-slide', {'slide': self.slides[11].pk}, meeting.pk).status_code, 201)
        self.assertEqual(self.close_term().json()['status'], 'closed')
        self.assertEqual(self.close_term().status_code, 200)
        self.assertEqual(self.work()['sessions'][0]['session_id'], meeting.pk)
        later = meeting.started_at + timedelta(minutes=31)
        with patch('core.scheduled_sessions.timezone.now', return_value=later):
            self.assertEqual(self.end(meeting).status_code, 200)
        saved = self.client.get(reverse('lesson-detail', args=[meeting.lesson_id])).json()
        self.assertEqual(saved['last_slide_number'], 12)
        self.assertFalse(saved['can_continue'])
        self.assertIn('closed', saved['blocking_reason'])
        self.assertEqual(self.post('lesson-continue', self.continuation_data(meeting, occurrence=self.later.pk,
            cameras=[self.camera.pk]), meeting.lesson_id).status_code, 400)
        analytics = self.client.get(reverse('session-analytics', args=[meeting.pk])).json()['session']
        self.assertEqual(analytics['duration_seconds'], 31 * 60)
        self.assertEqual(analytics['schedule']['occurrence'], self.first.pk)
        self.assertEqual(analytics['schedule']['term_name'], self.term.name)
        self.assertNotEqual(analytics['schedule']['ends_at'], analytics['ended_at'])
        csv_bytes, report = self.export(meeting, 'csv')
        csv_row = next(csv.DictReader(io.StringIO(csv_bytes.decode())))
        self.assertEqual(csv_row['Term'], self.term.name)
        self.assertEqual(csv_row['Planned End'], analytics['schedule']['ends_at'])
        self.assertIn(later.isoformat(), csv_row['Actual End'])
        self.assertEqual(report['schedule'], analytics['schedule'])
        pdf, _ = self.export(meeting, 'pdf')
        with pymupdf.open(stream=pdf, filetype='pdf') as document:
            self.assertIn('Planned:', document[0].get_text())
            self.assertIn('Actual:', document[0].get_text())
        self.assertEqual(self.post('lesson-finish', {'expected_revision': saved['revision']}, meeting.lesson_id).status_code, 200)
        unchanged_report = self.client.get(reverse('report-download', args=[report['id']]))
        self.assertEqual(b''.join(unchanged_report.streaming_content), csv_bytes)

    def test_expired_term_disallows_new_work_and_allows_an_explicit_extension(self):
        beyond = datetime.combine(self.term.end_date + timedelta(days=1), time.min, ZoneInfo(self.term.timezone))
        with patch('core.scheduled_sessions.timezone.now', return_value=beyond):
            prepare = self.post('session-prepare', self.selected())
            self.assertEqual(prepare.status_code, 400)
            self.assertIn('academic term has ended', prepare.json()['subject'][0])
            self.client.force_login(self.admin)
            self.assertTrue(self.client.get(reverse('academic-term-detail', args=[self.term.pk])).json()['has_ended'])
            self.assertEqual(self.post('term-schedule-publish', pk=self.term.pk).status_code, 400)
            extension = self.post('academic-term-extend', {'end_date': (self.term.end_date + timedelta(days=12)).isoformat()}, self.term.pk)
            self.assertEqual(extension.status_code, 200, extension.content)
            self.assertFalse(extension.json()['has_ended'])
        self.assertEqual(ScheduledOccurrence.objects.count(), 2)

    def test_close_requires_readiness_to_release_an_existing_preparation(self):
        self.assertEqual(self.post('session-prepare', self.selected()).status_code, 201)
        self.assertEqual(self.close_term().status_code, 400)
        self.term.refresh_from_db()
        self.assertEqual(self.term.status, 'active')

    def copy_details(self):
        start = self.term.end_date + timedelta(days=7)
        return {'academic_year': 'Next year', 'name': 'Next term', 'start_date': start.isoformat(),
                'end_date': (start + timedelta(days=21)).isoformat(), 'subject_ids': [self.subject.pk]}

    def test_copy_creates_selected_drafts_without_dates_or_history(self):
        ClassSchedule.objects.create(subject=self.subject, weekday=0, start_time=time(9), end_time=time(10),
                                     effective_start=self.term.start_date, effective_end=self.term.end_date, dirty=False)
        peer_id = self.peer_selection(self.later)['subject']
        self.assertEqual(self.close_term().status_code, 200)
        self.client.force_login(self.admin)
        result = self.post('academic-term-copy', self.copy_details(), self.term.pk)
        self.assertEqual(result.status_code, 201, result.content)
        copied = AcademicTerm.objects.get(pk=result.json()['id'])
        self.assertEqual(copied.status, 'draft')
        offering = copied.offerings.get()
        self.assertEqual(offering.subject_code, self.subject.subject_code)
        self.assertNotEqual(offering.pk, self.subject.pk)
        self.assertFalse(copied.offerings.filter(pk=peer_id).exists())
        slot = offering.weekly_slots.get()
        self.assertTrue(slot.dirty)
        self.assertEqual((slot.effective_start, slot.effective_end), (copied.start_date, copied.end_date))
        self.assertEqual(copied.timezone, self.term.timezone)
        self.assertFalse(offering.scheduled_dates.exists() or offering.sessions.exists() or offering.lessons.exists())

    def test_term_actions_are_organization_admin_only(self):
        self.assertEqual(self.post('academic-term-close', pk=self.term.pk).status_code, 403)
        self.assertEqual(self.post('academic-term-copy', self.copy_details(), self.term.pk).status_code, 403)
        outsider = User.objects.create_user(username='outside', role=User.Role.ORG_ADMIN, organization=Organization.objects.create(
            organization_name='Outside', organization_code='OUT',
        ))
        self.client.force_login(outsider)
        for name in ('academic-term-close', 'academic-term-copy', 'academic-term-extend'):
            self.assertEqual(self.post(name, self.copy_details(), self.term.pk).status_code, 404)


class TermClosureRaceTests(PilotFixtures, TransactionTestCase):
    @skipUnlessDBFeature('has_select_for_update')
    def test_close_and_prepare_cannot_both_succeed(self):
        term = self.subject.academic_term
        barrier = Barrier(2)

        def request(user, name, data, pk=None):
            close_old_connections()
            try:
                browser = Client()
                browser.force_login(user)
                barrier.wait(timeout=10)
                return self.post(name, data, pk, client=browser).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            close = pool.submit(request, self.admin, 'academic-term-close', {}, term.pk)
            prepare = pool.submit(request, self.teacher, 'session-prepare', self.selected())
            outcomes = close.result(), prepare.result()
        self.assertIn(outcomes, [(200, 400), (400, 201)])
        term.refresh_from_db()
        self.assertEqual(term.status == 'closed', not ClassroomSession.objects.exists())
