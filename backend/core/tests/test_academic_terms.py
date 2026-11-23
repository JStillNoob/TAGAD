from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from ..models import AcademicTerm, Classroom, Organization, Subject, User


class AcademicTermsTests(TestCase):
    term_data = {
        'academic_year': '2026–2027', 'name': 'Semester 1',
        'start_date': '2026-08-01', 'end_date': '2026-12-31', 'timezone': 'Asia/Manila',
    }

    def setUp(self):
        self.school = Organization.objects.create(organization_code='SCHOOL', organization_name='School')
        self.other_school = Organization.objects.create(organization_code='OTHER', organization_name='Other')
        self.admin = User.objects.create_user(username='admin', organization=self.school, role=User.Role.ORG_ADMIN)
        self.teacher = User.objects.create_user(username='teacher', organization=self.school)
        self.room = Classroom.objects.create(organization=self.school, room_code='201')
        self.terms = reverse('academic-term-list')
        self.subjects = reverse('subject-list')
        self.client.force_login(self.admin)

    def create_term(self):
        response = self.client.post(self.terms, self.term_data, content_type='application/json')
        self.assertEqual(response.status_code, 201, response.content)
        return AcademicTerm.objects.get(pk=response.json()['id'])

    def subject_data(self, **overrides):
        return {
            'subject_code': 'IT23', 'subject_name': 'IT Systems', 'classroom': self.room.pk,
            'teacher': self.teacher.pk, **overrides,
        }

    def test_admin_manages_own_draft_terms_and_dates_are_validated(self):
        term = self.create_term()
        other = AcademicTerm.objects.create(organization=self.other_school, **self.term_data)
        self.assertEqual(term.status, AcademicTerm.Status.DRAFT)
        results = self.client.get(self.terms).json()['results']
        self.assertEqual([item['id'] for item in results], [term.pk])
        self.assertEqual(self.client.get(reverse('academic-term-detail', args=[other.pk])).status_code, 404)
        detail = reverse('academic-term-detail', args=[term.pk])
        for data, field in (({'end_date': '2026-07-31'}, 'end_date'), ({'timezone': 'Mars/Test'}, 'timezone')):
            response = self.client.patch(detail, data, content_type='application/json')
            self.assertEqual(response.status_code, 400)
            self.assertIn(field, response.json())
        duplicate = self.client.post(self.terms, {**self.term_data, 'name': 'semester 1'}, content_type='application/json')
        self.assertEqual(duplicate.status_code, 400)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.terms).status_code, 403)

    def test_subject_code_can_repeat_across_sections_and_terms(self):
        term = self.create_term()
        next_term = AcademicTerm.objects.create(organization=self.school, **{**self.term_data, 'name': 'Semester 2'})
        for fields in ({}, {'academic_term': term.pk, 'section': 'A'}, {'academic_term': term.pk, 'section': 'B'},
                       {'academic_term': next_term.pk, 'section': 'A'}):
            response = self.client.post(self.subjects, self.subject_data(**fields), content_type='application/json')
            self.assertEqual(response.status_code, 201, response.content)
        duplicate = self.client.post(self.subjects, self.subject_data(academic_term=term.pk, section=' a '), content_type='application/json')
        self.assertIn('section', duplicate.json())
        self.assertEqual(duplicate.status_code, 400)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Subject.objects.create(
                classroom=self.room, teacher=self.teacher, subject_code='it23', subject_name='Duplicate',
                academic_term=term, section=' a ',
            )

    def test_offering_rejects_other_school_term_and_blank_section(self):
        term = self.create_term()
        other = AcademicTerm.objects.create(organization=self.other_school, **self.term_data)
        for fields, field in (({'academic_term': other.pk, 'section': 'A'}, 'academic_term'),
                              ({'academic_term': term.pk, 'section': '   '}, 'section')):
            response = self.client.post(self.subjects, self.subject_data(**fields), content_type='application/json')
            self.assertEqual(response.status_code, 400)
            self.assertIn(field, response.json())

    def test_draft_class_stays_out_of_teaching_flow_and_legacy_still_appears(self):
        term = self.create_term()
        legacy = self.client.post(self.subjects, self.subject_data(), content_type='application/json').json()
        draft = self.client.post(self.subjects, self.subject_data(academic_term=term.pk, section='A'), content_type='application/json').json()
        self.client.force_login(self.teacher)
        response = self.client.get(reverse('session-subject-list'))
        self.assertEqual([item['id'] for item in response.json()['results']], [legacy['id']])
        response = self.client.post(reverse('session-prepare'), {'subject': draft['id'], 'presentation': 9999}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('subject', response.json())
