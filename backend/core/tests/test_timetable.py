from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.db import close_old_connections, connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from ..models import AcademicTerm, Classroom, Organization, ScheduledOccurrence, User


class ScheduleFixtures:
    def setUp(self):
        self.school = Organization.objects.create(organization_code='SCHOOL', organization_name='School')
        self.admin = User.objects.create_user(username='admin', organization=self.school, role=User.Role.ORG_ADMIN)
        self.teacher = User.objects.create_user(username='teacher', organization=self.school)
        self.second_teacher = User.objects.create_user(username='teacher-two', organization=self.school)
        self.room = Classroom.objects.create(organization=self.school, room_code='201')
        self.second_room = Classroom.objects.create(organization=self.school, room_code='202')
        day = timezone.localdate() + timedelta(days=7)
        self.monday = day + timedelta(days=(-day.weekday()) % 7)
        self.term = self.make_term('Semester 1')
        self.client.force_login(self.admin)

    def make_term(self, name):
        return AcademicTerm.objects.create(
            organization=self.school, academic_year='2026–2027', name=name,
            start_date=self.monday, end_date=self.monday + timedelta(days=13), timezone='Asia/Manila',
        )

    def draft(self, code, start='08:00', end='09:00', *, section='A', room=None, teacher=None, term=None, **slot):
        response = self.client.post(reverse('term-schedule', args=[(term or self.term).pk]), {
            'class': {'subject_code': code, 'subject_name': code, 'classroom': (room or self.room).pk,
                      'teacher': (teacher or self.teacher).pk, 'section': section},
            'slots': [{'weekday': 0, 'start_time': start, 'end_time': end, **slot}],
        }, content_type='application/json')
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def publish_term(self, term=None):
        return self.client.post(reverse('term-schedule-publish', args=[(term or self.term).pk]))


class ScheduleTests(ScheduleFixtures, TestCase):
    def test_week_returns_only_published_dates_for_term_with_exceptions(self):
        published = self.draft('IT23')
        week = reverse('term-schedule-week', args=[self.term.pk])
        start = self.monday.isoformat()
        self.assertEqual(self.client.get(week, {'start': start}).json(), [])
        self.assertEqual(self.publish_term().status_code, 200)
        self.draft('DRAFT', '10:00', '11:00', section='B')
        other = self.make_term('Other term')
        self.draft('OTHER', '11:00', '12:00', term=other, section='C')
        self.assertEqual(self.publish_term(other).status_code, 200)

        first, = self.client.get(week, {'start': start}).json()
        self.assertEqual(first['subject']['code'], 'IT23')
        self.assertTrue(first['can_cancel'])
        self.assertEqual(self.client.post(reverse('term-schedule-cancel', args=[self.term.pk, first['id']])).status_code, 200)
        makeup = self.client.post(reverse('term-schedule-dates', args=[self.term.pk, published['subject_id']]), {
            'date': (self.monday + timedelta(days=1)).isoformat(),
            'start_time': '08:00', 'end_time': '09:00',
        }, content_type='application/json')
        self.assertEqual(makeup.status_code, 201, makeup.content)
        cancelled, replacement = self.client.get(week, {'start': start}).json()
        self.assertTrue(cancelled['cancelled'])
        self.assertFalse(cancelled['can_cancel'])
        self.assertEqual(replacement, makeup.json())
        self.assertEqual(self.client.get(week, {'start': '9999-12-31'}).status_code, 400)
        self.assertEqual(self.client.get(week).status_code, 400)

        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(week, {'start': start}).status_code, 403)
        other_school = Organization.objects.create(organization_code='ELSE', organization_name='Other school')
        outsider = User.objects.create_user(username='outsider', organization=other_school, role=User.Role.ORG_ADMIN)
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(week, {'start': start}).status_code, 404)

    def test_back_to_back_release_conflict_and_failed_publish_preserves_dates(self):
        first = self.draft('IT23')
        second = self.draft('MATH', '09:00', '10:00', section='B', teacher=self.second_teacher)
        self.assertFalse(ScheduledOccurrence.objects.exists())
        self.assertEqual(self.publish_term().status_code, 200)
        self.assertEqual(ScheduledOccurrence.objects.count(), 4)
        original = list(ScheduledOccurrence.objects.order_by('pk').values_list('pk', 'starts_at'))
        slot_id = second['slot_ids'][0]
        edited = self.client.patch(reverse('term-schedule-slot', args=[self.term.pk, slot_id]), {
            'weekday': 0, 'start_time': '08:45', 'end_time': '10:00',
        }, content_type='application/json')
        self.assertEqual(edited.status_code, 200, edited.content)
        blocked = self.publish_term()
        self.assertEqual(blocked.status_code, 400, blocked.content)
        self.assertIn('Room 201', blocked.json()['detail'])
        self.assertEqual(int(blocked.json()['schedule_id']), slot_id)
        self.assertEqual(list(ScheduledOccurrence.objects.order_by('pk').values_list('pk', 'starts_at')), original)
        self.assertNotEqual(first['subject_id'], second['subject_id'])

    def test_teacher_and_room_conflicts_across_terms_and_disjoint_actual_dates(self):
        self.draft('IT23', effective_end=self.monday.isoformat())
        self.assertEqual(self.publish_term().status_code, 200)
        second = self.make_term('Semester 2')
        self.draft('PHYS', '08:30', '09:30', term=second, section='B', room=self.second_room)
        self.assertIn('teacher', self.publish_term(second).json()['detail'])
        third = self.make_term('Semester 3')
        self.draft('ART', '08:30', '09:30', term=third, section='B', teacher=self.second_teacher,
                   effective_start=(self.monday + timedelta(days=1)).isoformat())
        self.assertEqual(self.publish_term(third).status_code, 200)

    def test_case_insensitive_section_conflict(self):
        self.draft('IT23', section='Grade 12-A')
        self.draft('PHYS', '08:30', '09:30', section='grade 12-a', room=self.second_room, teacher=self.second_teacher)
        response = self.publish_term()
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('Grade 12-A', response.json()['detail'])

    def test_single_date_cancellation_and_makeup_leave_other_week_and_refuse_overlap(self):
        draft = self.draft('IT23')
        self.assertEqual(self.publish_term().status_code, 200)
        url = reverse('term-schedule-dates', args=[self.term.pk, draft['subject_id']])
        first, later = self.client.get(url).json()
        cancel = self.client.post(reverse('term-schedule-cancel', args=[self.term.pk, first['id']]))
        self.assertTrue(cancel.json()['cancelled'])
        for day, code in ((later['date'], 400), (first['date'], 201)):
            result = self.client.post(url, {'date': day, 'start_time': '08:00', 'end_time': '09:00'}, content_type='application/json')
            self.assertEqual(result.status_code, code, result.content)
        self.assertEqual(sum(row['cancelled'] for row in self.client.get(url).json()), 1)
        self.assertEqual(sum(row['makeup'] for row in self.client.get(url).json()), 1)

    def test_republishing_only_changes_future_dates_and_increments_revision(self):
        draft = self.draft('IT23')
        self.assertEqual(self.publish_term().status_code, 200)
        earlier, later = ScheduledOccurrence.objects.order_by('starts_at')
        slot = reverse('term-schedule-slot', args=[self.term.pk, draft['slot_ids'][0]])
        self.assertEqual(self.client.patch(slot, {
            'weekday': 0, 'start_time': '09:00', 'end_time': '10:00',
        }, content_type='application/json').status_code, 200)
        with patch('core.timetable.timezone.now', return_value=earlier.ends_at + timedelta(days=1)):
            self.assertEqual(self.publish_term().status_code, 200)
        self.assertEqual(ScheduledOccurrence.objects.get(pk=earlier.pk).starts_at, earlier.starts_at)
        updated = ScheduledOccurrence.objects.get(pk=later.pk)
        self.assertEqual(updated.starts_at, later.starts_at + timedelta(hours=1))
        self.assertEqual(updated.revision, later.revision + 1)

    def test_other_roles_and_schools_are_isolated(self):
        self.draft('IT23')
        url = reverse('term-schedule', args=[self.term.pk])
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(url).status_code, 403)
        other = Organization.objects.create(organization_code='OTHER', organization_name='Other')
        other_admin = User.objects.create_user(username='other-admin', role=User.Role.ORG_ADMIN, organization=other)
        self.client.force_login(other_admin)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_teacher_reads_only_own_published_dates_for_today(self):
        first = self.draft('IT23')
        self.draft('ART', '09:00', '10:00', section='B', teacher=self.second_teacher)
        self.assertEqual(self.publish_term().status_code, 200)
        now = ScheduledOccurrence.objects.filter(subject_id=first['subject_id']).earliest('starts_at').starts_at
        self.client.force_login(self.teacher)
        with patch('core.timetable_views.timezone.now', return_value=now):
            dates = self.client.get(reverse('my-schedule')).json()
        self.assertEqual([row['subject']['id'] for row in dates], [first['subject_id']])
        self.assertFalse(dates[0]['can_cancel'])

    def test_teacher_timetable_returns_only_own_published_slots_and_week_dates(self):
        own = self.draft('IT23', '08:00', '09:00', teacher=self.teacher, room=self.room)
        self.draft('MATH', '10:00', '11:00', teacher=self.second_teacher, room=self.second_room, section='B')
        self.assertEqual(self.publish_term().status_code, 200)
        self.draft('UNPUB', '13:00', '14:00', teacher=self.teacher, room=self.room, section='C')

        self.client.force_login(self.teacher)
        url = reverse('teacher-timetable')
        response = self.client.get(url, {'start': self.monday.isoformat()})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['selected_term']['id'], self.term.pk)
        self.assertEqual(payload['week_start'], self.monday.isoformat())
        self.assertEqual([slot['subject']['id'] for slot in payload['slots']], [own['subject_id']])
        self.assertEqual([row['subject']['id'] for row in payload['week_dates']], [own['subject_id']])
        self.assertFalse(payload['week_dates'][0]['can_cancel'])

        self.assertEqual(self.client.get(url, {'start': 'invalid-date'}).status_code, 400)
        self.assertEqual(self.client.get(url, {'term': '99999'}).status_code, 404)

        self.client.force_login(self.admin)
        admin_payload = self.client.get(url).json()
        self.assertEqual(admin_payload['slots'], [])
        self.assertEqual(admin_payload['week_dates'], [])


@skipUnless(connection.vendor == 'postgresql', 'Requires PostgreSQL row locks.')
class SchedulePublicationRaceTests(ScheduleFixtures, TransactionTestCase):
    def test_competing_term_publications_cannot_both_book_the_room(self):
        second = self.make_term('Semester 2')
        self.draft('IT23')
        self.draft('MATH', term=second, section='B', teacher=self.second_teacher)
        barrier = Barrier(2)

        def post(term_id):
            close_old_connections()
            try:
                client = Client()
                client.force_login(self.admin)
                barrier.wait(timeout=10)
                return client.post(reverse('term-schedule-publish', args=[term_id])).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(post, (self.term.pk, second.pk)))
        self.assertEqual(sorted(results), [200, 400])
        self.assertEqual(ScheduledOccurrence.objects.count(), 2)
