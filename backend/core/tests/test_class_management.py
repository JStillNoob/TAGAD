from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from ..models import (
    Camera,
    Classroom,
    ClassroomSession,
    Organization,
    Presentation,
    SessionCamera,
    Subject,
    SystemLog,
)


User = get_user_model()


class ClassManagementTests(TestCase):
    password = 'A-strong-class-management-password-2026'

    def setUp(self):
        self.organization = Organization.objects.create(
            organization_name='Tagad University',
            organization_code='TAGAD-U',
        )
        self.other_organization = Organization.objects.create(
            organization_name='Other University',
            organization_code='OTHER-U',
        )
        self.system_admin = User.objects.create_superuser(
            username='system.admin',
            email='system@example.com',
            password=self.password,
            role=User.Role.SYSTEM_ADMIN,
        )
        self.org_admin = User.objects.create_user(
            username='org.admin',
            email='org.admin@example.com',
            password=self.password,
            organization=self.organization,
            role=User.Role.ORG_ADMIN,
        )
        self.teacher = User.objects.create_user(
            username='teacher.one',
            email='teacher.one@example.com',
            password=self.password,
            organization=self.organization,
            role=User.Role.TEACHER,
        )
        self.other_teacher = User.objects.create_user(
            username='teacher.other',
            email='teacher.other@example.com',
            password=self.password,
            organization=self.other_organization,
            role=User.Role.TEACHER,
        )
        self.classroom = Classroom.objects.create(
            organization=self.organization,
            room_code='ROOM-101',
            building='Main Building',
            capacity=40,
        )
        self.other_classroom = Classroom.objects.create(
            organization=self.other_organization,
            room_code='ROOM-201',
            building='Other Building',
            capacity=30,
        )
        self.subject = Subject.objects.create(
            classroom=self.classroom,
            teacher=self.teacher,
            subject_code='IT-301',
            subject_name='Data Structures',
        )
        self.other_subject = Subject.objects.create(
            classroom=self.other_classroom,
            teacher=self.other_teacher,
            subject_code='IT-401',
            subject_name='Networks',
        )

    def classroom_payload(self, **overrides):
        payload = {
            'organization': self.organization.pk,
            'room_code': 'ROOM-102',
            'building': 'Annex Building',
            'capacity': 35,
        }
        payload.update(overrides)
        return payload

    def subject_payload(self, **overrides):
        payload = {
            'classroom': self.classroom.pk,
            'teacher': self.teacher.pk,
            'subject_code': 'IT-302',
            'subject_name': 'Database Management',
        }
        payload.update(overrides)
        return payload

    def camera_payload(self, **overrides):
        payload = {
            'classroom': self.classroom.pk,
            'camera_name': 'Front Camera',
            'ip_address': '192.0.2.20',
            'position': 'front',
            'status': 'active',
        }
        payload.update(overrides)
        return payload

    def test_system_admin_cannot_access_organization_class_data(self):
        self.client.force_login(self.system_admin)

        classrooms = self.client.get(reverse('classroom-list'))
        subjects = self.client.get(reverse('subject-list'))

        self.assertEqual(classrooms.status_code, 403)
        self.assertEqual(subjects.status_code, 403)

    def test_org_admin_is_scoped_to_own_organization(self):
        self.client.force_login(self.org_admin)

        classrooms = self.client.get(reverse('classroom-list'))
        subjects = self.client.get(reverse('subject-list'))

        self.assertEqual([item['id'] for item in classrooms.json()['results']], [self.classroom.pk])
        self.assertEqual([item['id'] for item in subjects.json()['results']], [self.subject.pk])
        self.assertEqual(
            self.client.patch(
                reverse('classroom-detail', args=[self.other_classroom.pk]),
                {'building': 'Forbidden'},
                content_type='application/json',
            ).status_code,
            404,
        )

    def test_teacher_sees_only_assigned_subjects_and_related_classrooms(self):
        second_classroom = Classroom.objects.create(
            organization=self.organization,
            room_code='ROOM-103',
        )
        self.client.force_login(self.teacher)

        classrooms = self.client.get(reverse('classroom-list'))
        subjects = self.client.get(reverse('subject-list'))

        self.assertEqual([item['id'] for item in classrooms.json()['results']], [self.classroom.pk])
        self.assertNotIn(second_classroom.pk, [
            item['id'] for item in classrooms.json()['results']
        ])
        self.assertEqual([item['id'] for item in subjects.json()['results']], [self.subject.pk])

    def test_teacher_and_anonymous_user_cannot_mutate_classes(self):
        self.client.force_login(self.teacher)
        teacher_create = self.client.post(
            reverse('classroom-list'),
            self.classroom_payload(),
            content_type='application/json',
        )
        teacher_update = self.client.patch(
            reverse('subject-detail', args=[self.subject.pk]),
            {'subject_name': 'Forbidden'},
            content_type='application/json',
        )
        self.client.logout()
        anonymous_list = self.client.get(reverse('classroom-list'))

        self.assertEqual(teacher_create.status_code, 403)
        self.assertEqual(teacher_update.status_code, 403)
        self.assertIn(anonymous_list.status_code, (401, 403))

    def test_org_admin_creates_classroom_in_own_organization_and_logs_it(self):
        self.client.force_login(self.org_admin)

        response = self.client.post(
            reverse('classroom-list'),
            self.classroom_payload(),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 201)
        classroom = Classroom.objects.get(pk=response.json()['id'])
        self.assertEqual(classroom.organization, self.organization)
        self.assertTrue(SystemLog.objects.filter(
            user=self.org_admin,
            activity__contains='Created classroom',
        ).exists())

    def test_classroom_validation_rejects_bad_capacity_and_duplicate_code(self):
        self.client.force_login(self.org_admin)

        bad_capacity = self.client.post(
            reverse('classroom-list'),
            self.classroom_payload(capacity=0),
            content_type='application/json',
        )
        duplicate_code = self.client.post(
            reverse('classroom-list'),
            self.classroom_payload(room_code=self.classroom.room_code.lower()),
            content_type='application/json',
        )

        self.assertEqual(bad_capacity.status_code, 400)
        self.assertIn('capacity', bad_capacity.json())
        self.assertEqual(duplicate_code.status_code, 400)
        self.assertIn('room_code', duplicate_code.json())

    def test_classroom_with_dependencies_is_archived_without_cascading(self):
        self.client.force_login(self.org_admin)

        camera = Camera.objects.create(
            classroom=self.classroom,
            camera_name='Front Camera',
            position='front',
        )
        response = self.client.delete(
            reverse('classroom-detail', args=[self.classroom.pk]),
        )

        self.assertEqual(response.status_code, 204)
        self.classroom.refresh_from_db()
        self.assertTrue(self.classroom.is_archived)
        self.assertTrue(Subject.objects.filter(pk=self.subject.pk, archived_at__isnull=True).exists())
        self.assertTrue(Camera.objects.filter(pk=camera.pk, archived_at__isnull=True).exists())

    def test_classroom_with_dependencies_cannot_change_organization(self):
        self.client.force_login(self.org_admin)

        response = self.client.patch(
            reverse('classroom-detail', args=[self.classroom.pk]),
            {'organization': self.other_organization.pk},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('organization', response.json())
        self.classroom.refresh_from_db()
        self.assertEqual(self.classroom.organization, self.organization)

    def test_empty_classroom_is_archived_and_logged(self):
        empty = Classroom.objects.create(
            organization=self.organization,
            room_code='EMPTY-ROOM',
        )
        self.client.force_login(self.org_admin)

        response = self.client.delete(reverse('classroom-detail', args=[empty.pk]))

        self.assertEqual(response.status_code, 204)
        empty.refresh_from_db()
        self.assertTrue(empty.is_archived)
        self.assertTrue(SystemLog.objects.filter(
            user=self.org_admin,
            activity__contains='Archived classroom',
        ).exists())

    def test_subject_teacher_must_belong_to_classroom_organization(self):
        self.client.force_login(self.org_admin)

        response = self.client.post(
            reverse('subject-list'),
            self.subject_payload(teacher=self.other_teacher.pk),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('teacher', response.json())

    def test_org_admin_cannot_create_subject_in_another_organization(self):
        self.client.force_login(self.org_admin)

        response = self.client.post(
            reverse('subject-list'),
            self.subject_payload(
                classroom=self.other_classroom.pk,
                teacher=self.other_teacher.pk,
            ),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('classroom', response.json())

    def test_org_admin_creates_updates_and_logs_subject(self):
        self.client.force_login(self.org_admin)

        created = self.client.post(
            reverse('subject-list'),
            self.subject_payload(),
            content_type='application/json',
        )
        updated = self.client.patch(
            reverse('subject-detail', args=[created.json()['id']]),
            {'subject_name': 'Updated Database Management'},
            content_type='application/json',
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()['subject_name'], 'Updated Database Management')
        self.assertTrue(SystemLog.objects.filter(
            user=self.org_admin,
            activity__contains='Created subject',
        ).exists())
        self.assertTrue(SystemLog.objects.filter(
            user=self.org_admin,
            activity__contains='Updated subject',
        ).exists())

    def test_subject_validation_rejects_duplicate_code(self):
        self.client.force_login(self.org_admin)

        response = self.client.post(
            reverse('subject-list'),
            self.subject_payload(subject_code=self.subject.subject_code.lower()),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('subject_code', response.json())

    def test_subject_with_session_history_cannot_be_deleted(self):
        presentation = Presentation.objects.create(
            user=self.teacher,
            title='Lecture',
            file_name='lecture.pptx',
            file_path='/tmp/lecture.pptx',
            total_slides=10,
        )
        ClassroomSession.objects.create(
            user=self.teacher,
            subject=self.subject,
            presentation=presentation,
            session_date=date(2026, 9, 7),
            started_at=timezone.now(),
        )
        self.client.force_login(self.org_admin)

        response = self.client.delete(reverse('subject-detail', args=[self.subject.pk]))

        self.assertEqual(response.status_code, 400)
        self.assertTrue(Subject.objects.filter(pk=self.subject.pk).exists())

    def test_subject_without_history_is_archived(self):
        self.client.force_login(self.org_admin)

        response = self.client.delete(reverse('subject-detail', args=[self.subject.pk]))

        self.assertEqual(response.status_code, 204)
        self.subject.refresh_from_db()
        self.assertTrue(self.subject.is_archived)

    def test_class_options_are_scoped_by_role(self):
        self.client.force_login(self.system_admin)
        system_response = self.client.get(reverse('class-management-options'))

        self.client.force_login(self.org_admin)
        org_options = self.client.get(reverse('class-management-options')).json()

        self.client.force_login(self.teacher)
        teacher_options = self.client.get(reverse('class-management-options')).json()

        self.assertEqual(system_response.status_code, 403)
        self.assertNotIn('organizations', org_options)
        self.assertNotIn('teachers', teacher_options)
        self.assertEqual(org_options['summary'], {
            'classrooms': 1,
            'subjects': 1,
            'cameras': 0,
            'capacity': self.classroom.capacity,
        })
        self.assertEqual(teacher_options['summary'], org_options['summary'])

    def test_configuration_lookups_are_paginated_searchable_and_scoped(self):
        extra_classrooms = Classroom.objects.bulk_create([
            Classroom(
                organization=self.organization,
                room_code=f'LOOKUP-{number:03d}',
                building='Lookup Wing',
            )
            for number in range(1, 22)
        ])
        User.objects.bulk_create([
            User(
                username=f'lookup.teacher.{number:03d}',
                organization=self.organization,
                role=User.Role.TEACHER,
                status=User.Status.ACTIVE,
                is_active=True,
            )
            for number in range(1, 22)
        ])
        url = reverse('configuration-options')
        self.client.force_login(self.org_admin)

        classrooms = self.client.get(url, {'kind': 'classrooms'})
        selected = self.client.get(url, {
            'kind': 'classrooms',
            'selected': extra_classrooms[-1].pk,
        })
        searched = self.client.get(url, {
            'kind': 'classrooms',
            'search': 'LOOKUP-021',
        })
        teachers = self.client.get(url, {'kind': 'teachers', 'page': 2})
        organizations = self.client.get(url, {'kind': 'organizations'})

        self.assertEqual(classrooms.status_code, 200)
        self.assertEqual(classrooms.json()['count'], 22)
        self.assertEqual(len(classrooms.json()['results']), 20)
        self.assertEqual(selected.json()['results'][0]['id'], extra_classrooms[-1].pk)
        self.assertEqual([item['id'] for item in searched.json()['results']], [
            extra_classrooms[-1].pk,
        ])
        self.assertEqual(teachers.json()['count'], 22)
        self.assertEqual(len(teachers.json()['results']), 2)
        self.assertEqual(organizations.json()['results'], [{
            'id': self.organization.pk,
            'label': self.organization.organization_name,
            'code': self.organization.organization_code,
        }])

        blocked = self.client.get(url, {
            'kind': 'classrooms',
            'search': self.other_classroom.room_code,
        })
        self.assertEqual(blocked.json()['count'], 0)

    def test_configuration_lookups_reject_unknown_kinds_and_teachers(self):
        url = reverse('configuration-options')
        self.client.force_login(self.org_admin)
        self.assertEqual(self.client.get(url, {'kind': 'unknown'}).status_code, 400)

        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(url, {'kind': 'classrooms'}).status_code, 403)

    def test_class_mutations_require_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.org_admin)

        response = csrf_client.post(
            reverse('classroom-list'),
            self.classroom_payload(),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 403)

    def test_camera_lists_are_scoped_for_each_role(self):
        camera = Camera.objects.create(
            classroom=self.classroom,
            camera_name='Front Camera',
            position='front',
        )
        other_camera = Camera.objects.create(
            classroom=self.other_classroom,
            camera_name='Other Front Camera',
            position='front',
        )

        self.client.force_login(self.system_admin)
        system_response = self.client.get(reverse('camera-list'))
        self.client.force_login(self.org_admin)
        org_response = self.client.get(reverse('camera-list'))
        self.client.force_login(self.teacher)
        teacher_response = self.client.get(reverse('camera-list'))

        self.assertEqual(system_response.status_code, 403)
        self.assertEqual([item['id'] for item in org_response.json()['results']], [camera.pk])
        self.assertEqual([item['id'] for item in teacher_response.json()['results']], [camera.pk])

    def test_camera_list_is_paginated_without_crossing_organization_scope(self):
        Camera.objects.create(
            classroom=self.classroom,
            camera_name='Front Camera',
            position=Camera.Position.FRONT,
        )
        for number in range(1, 22):
            classroom = Classroom.objects.create(
                organization=self.organization,
                room_code=f'CAMERA-PAGE-{number:03d}',
            )
            Camera.objects.create(
                classroom=classroom,
                camera_name=f'Paged Camera {number:03d}',
                position=Camera.Position.FRONT,
            )
        Camera.objects.create(
            classroom=self.other_classroom,
            camera_name='Other Camera',
            position=Camera.Position.FRONT,
        )
        self.client.force_login(self.org_admin)

        response = self.client.get(reverse('camera-list'), {'page': 2})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['count'], 22)
        self.assertEqual(len(response.json()['results']), 2)
        self.assertTrue(all(
            item['organization'] == self.organization.pk
            for item in response.json()['results']
        ))

    def test_org_admin_creates_and_updates_camera_with_audit_logs(self):
        self.client.force_login(self.org_admin)

        created = self.client.post(
            reverse('camera-list'),
            self.camera_payload(),
            content_type='application/json',
        )
        updated = self.client.patch(
            reverse('camera-detail', args=[created.json()['id']]),
            {'camera_name': 'Main Front Camera', 'status': 'inactive'},
            content_type='application/json',
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()['classroom_room_code'], self.classroom.room_code)
        self.assertEqual(created.json()['ip_address'], '192.0.2.20')
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()['camera_name'], 'Main Front Camera')
        self.assertEqual(updated.json()['status'], 'inactive')
        self.assertTrue(SystemLog.objects.filter(
            user=self.org_admin,
            activity__contains='Created camera',
        ).exists())
        self.assertTrue(SystemLog.objects.filter(
            user=self.org_admin,
            activity__contains='Updated camera',
        ).exists())

    def test_org_admin_cannot_create_or_update_camera_in_another_organization(self):
        foreign_camera = Camera.objects.create(
            classroom=self.other_classroom,
            camera_name='Foreign Camera',
            position='front',
        )
        self.client.force_login(self.org_admin)

        create_response = self.client.post(
            reverse('camera-list'),
            self.camera_payload(classroom=self.other_classroom.pk),
            content_type='application/json',
        )
        update_response = self.client.patch(
            reverse('camera-detail', args=[foreign_camera.pk]),
            {'camera_name': 'Forbidden'},
            content_type='application/json',
        )

        self.assertEqual(create_response.status_code, 400)
        self.assertIn('classroom', create_response.json())
        self.assertEqual(update_response.status_code, 404)

    def test_camera_ip_address_is_unique_within_each_organization(self):
        second_classroom = Classroom.objects.create(
            organization=self.organization,
            room_code='ROOM-102-IP',
        )
        other_org_admin = User.objects.create_user(
            username='other.org.admin',
            email='other.org.admin@example.com',
            password=self.password,
            organization=self.other_organization,
            role=User.Role.ORG_ADMIN,
        )
        self.client.force_login(self.org_admin)
        first = self.client.post(
            reverse('camera-list'),
            self.camera_payload(),
            content_type='application/json',
        )
        duplicate_in_organization = self.client.post(
            reverse('camera-list'),
            self.camera_payload(
                classroom=second_classroom.pk,
                camera_name='Second Front Camera',
            ),
            content_type='application/json',
        )

        self.client.force_login(other_org_admin)
        reused_by_other_organization = self.client.post(
            reverse('camera-list'),
            self.camera_payload(classroom=self.other_classroom.pk),
            content_type='application/json',
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(duplicate_in_organization.status_code, 400)
        self.assertIn('ip_address', duplicate_in_organization.json())
        self.assertEqual(reused_by_other_organization.status_code, 201)

    def test_teacher_and_anonymous_user_cannot_mutate_cameras(self):
        self.client.force_login(self.teacher)
        teacher_response = self.client.post(
            reverse('camera-list'),
            self.camera_payload(),
            content_type='application/json',
        )
        self.client.logout()
        anonymous_response = self.client.get(reverse('camera-list'))

        self.assertEqual(teacher_response.status_code, 403)
        self.assertIn(anonymous_response.status_code, (401, 403))

    def test_camera_validation_enforces_position_and_unique_slot(self):
        Camera.objects.create(
            classroom=self.classroom,
            camera_name='Front Camera',
            position='front',
        )
        self.client.force_login(self.org_admin)

        bad_position = self.client.post(
            reverse('camera-list'),
            self.camera_payload(camera_name='Ceiling Camera', position='ceiling'),
            content_type='application/json',
        )
        duplicate_name = self.client.post(
            reverse('camera-list'),
            self.camera_payload(camera_name='front camera', position='left'),
            content_type='application/json',
        )
        duplicate_position = self.client.post(
            reverse('camera-list'),
            self.camera_payload(camera_name='Another Camera', position='front'),
            content_type='application/json',
        )

        self.assertEqual(bad_position.status_code, 400)
        self.assertIn('position', bad_position.json())
        self.assertEqual(duplicate_name.status_code, 400)
        self.assertIn('camera_name', duplicate_name.json())
        self.assertEqual(duplicate_position.status_code, 400)
        self.assertIn('position', duplicate_position.json())

    def test_database_enforces_camera_name_and_position_uniqueness(self):
        Camera.objects.create(
            classroom=self.classroom,
            camera_name='Front Camera',
            position='front',
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            Camera.objects.create(
                classroom=self.classroom,
                camera_name='front camera',
                position='left',
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Camera.objects.create(
                classroom=self.classroom,
                camera_name='Different Camera',
                position='front',
            )

    def test_unused_camera_is_archived_but_active_session_camera_is_protected(self):
        camera = Camera.objects.create(
            classroom=self.classroom,
            camera_name='Front Camera',
            position='front',
        )
        self.client.force_login(self.org_admin)
        unused_response = self.client.delete(reverse('camera-detail', args=[camera.pk]))

        protected_camera = Camera.objects.create(
            classroom=self.classroom,
            camera_name='Left Camera',
            position='left',
        )
        presentation = Presentation.objects.create(
            user=self.teacher,
            title='Camera Lecture',
            file_name='camera.pptx',
            file_path='/tmp/camera.pptx',
            total_slides=5,
        )
        session = ClassroomSession.objects.create(
            user=self.teacher,
            subject=self.subject,
            presentation=presentation,
            session_date=date(2026, 9, 7),
            started_at=timezone.now(),
        )
        SessionCamera.objects.create(session=session, camera=protected_camera)
        protected_response = self.client.delete(
            reverse('camera-detail', args=[protected_camera.pk]),
        )

        self.assertEqual(unused_response.status_code, 204)
        camera.refresh_from_db()
        self.assertTrue(camera.is_archived)
        self.assertEqual(protected_response.status_code, 400)
        self.assertTrue(Camera.objects.filter(pk=protected_camera.pk).exists())
        self.assertTrue(SystemLog.objects.filter(
            user=self.org_admin,
            activity__contains='Archived camera',
        ).exists())

    def test_class_options_include_camera_choices(self):
        self.client.force_login(self.org_admin)

        response = self.client.get(reverse('class-management-options'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['camera_positions'], [
            {'value': 'front', 'label': 'Front'},
            {'value': 'left', 'label': 'Left'},
            {'value': 'right', 'label': 'Right'},
        ])
        self.assertEqual(response.json()['camera_statuses'], [
            {'value': 'active', 'label': 'Active'},
            {'value': 'inactive', 'label': 'Disabled'},
        ])

    def test_org_admin_quick_setup_creates_room_cameras_and_subject_together(self):
        self.client.force_login(self.org_admin)

        response = self.client.post(
            reverse('class-management-quick-setup'),
            {
                'classroom': {
                    'organization': self.organization.pk,
                    'room_code': 'ROOM-QUICK',
                    'building': 'Technology Center',
                    'capacity': 45,
                },
                'cameras': [
                    {
                        'camera_name': 'ROOM-QUICK Front Camera',
                        'ip_address': '192.0.2.60',
                        'position': 'front',
                    },
                    {
                        'camera_name': 'ROOM-QUICK Left Camera',
                        'ip_address': '192.0.2.61',
                        'position': 'left',
                    },
                    {
                        'camera_name': 'ROOM-QUICK Right Camera',
                        'ip_address': '192.0.2.62',
                        'position': 'right',
                    },
                ],
                'subject': {
                    'subject_code': 'IT-QUICK',
                    'subject_name': 'Quick Setup Subject',
                    'teacher': self.teacher.pk,
                },
            },
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 201, response.json())
        classroom = Classroom.objects.get(room_code='ROOM-QUICK')
        self.assertEqual(classroom.organization, self.organization)
        self.assertEqual(classroom.cameras.count(), 3)
        self.assertEqual(
            dict(classroom.cameras.values_list('position', 'ip_address')),
            {
                'front': '192.0.2.60',
                'left': '192.0.2.61',
                'right': '192.0.2.62',
            },
        )
        self.assertTrue(Subject.objects.filter(
            classroom=classroom,
            teacher=self.teacher,
            subject_code='IT-QUICK',
        ).exists())
        self.assertTrue(SystemLog.objects.filter(
            user=self.org_admin,
            activity__contains='Completed quick setup',
        ).exists())

    def test_quick_setup_rolls_back_everything_when_a_nested_record_is_invalid(self):
        self.client.force_login(self.org_admin)

        response = self.client.post(
            reverse('class-management-quick-setup'),
            {
                'classroom': {
                    'organization': self.organization.pk,
                    'room_code': 'ROOM-ROLLBACK',
                    'building': '',
                    'capacity': 30,
                },
                'cameras': [
                    {'camera_name': 'Rollback Front', 'position': 'front'},
                    {'camera_name': 'Rollback Left', 'position': 'left'},
                ],
                'subject': {
                    'subject_code': self.subject.subject_code,
                    'subject_name': 'Duplicate Subject',
                    'teacher': self.teacher.pk,
                },
            },
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('subject', response.json())
        self.assertFalse(Classroom.objects.filter(room_code='ROOM-ROLLBACK').exists())
        self.assertFalse(Camera.objects.filter(camera_name__startswith='Rollback').exists())

    def test_quick_setup_adds_multiple_cameras_to_an_existing_room(self):
        Camera.objects.create(
            classroom=self.classroom,
            camera_name='Existing Front Camera',
            position='front',
        )
        self.client.force_login(self.org_admin)

        response = self.client.post(
            reverse('class-management-quick-setup'),
            {
                'classroom_id': self.classroom.pk,
                'cameras': [
                    {'camera_name': 'ROOM-101 Left Camera', 'position': 'left'},
                    {'camera_name': 'ROOM-101 Right Camera', 'position': 'right'},
                ],
                'subject': None,
            },
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 201, response.json())
        self.assertFalse(response.json()['created_classroom'])
        self.assertEqual(self.classroom.cameras.count(), 3)

    def test_teacher_cannot_use_quick_setup(self):
        self.client.force_login(self.teacher)

        response = self.client.post(
            reverse('class-management-quick-setup'),
            {
                'classroom_id': self.classroom.pk,
                'cameras': [{'camera_name': 'Left Camera', 'position': 'left'}],
            },
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 403)

    def test_different_organizations_share_room_and_legacy_subject_codes_with_isolation(self):
        other_admin = User.objects.create_user(
            username='other_org_admin',
            email='other.admin@example.com',
            password=self.password,
            first_name='Other',
            last_name='Admin',
            role=User.Role.ORG_ADMIN,
            organization=self.other_organization,
        )
        self.client.force_login(other_admin)

        shared_room = self.client.post(
            reverse('classroom-list'),
            {
                'organization': self.other_organization.pk,
                'room_code': self.classroom.room_code.lower(),
                'building': 'North Wing',
                'capacity': 40,
            },
            content_type='application/json',
        )
        self.assertEqual(shared_room.status_code, 201, shared_room.json())
        self.assertEqual(shared_room.json()['room_code'], self.classroom.room_code)

        duplicate_same_org_room = self.client.post(
            reverse('classroom-list'),
            {
                'organization': self.other_organization.pk,
                'room_code': self.classroom.room_code.lower(),
                'building': 'Duplicate Wing',
                'capacity': 30,
            },
            content_type='application/json',
        )
        self.assertEqual(duplicate_same_org_room.status_code, 400)
        self.assertIn('room_code', duplicate_same_org_room.json())

        shared_subject = self.client.post(
            reverse('subject-list'),
            {
                'subject_code': self.subject.subject_code.lower(),
                'subject_name': 'Second School Subject',
                'classroom': shared_room.json()['id'],
                'teacher': self.other_teacher.pk,
            },
            content_type='application/json',
        )
        self.assertEqual(shared_subject.status_code, 201, shared_subject.json())
        self.assertEqual(shared_subject.json()['subject_code'], self.subject.subject_code)

        # Legacy subject code must still be unique across classrooms in the same organization.
        duplicate_same_org_subject = self.client.post(
            reverse('subject-list'),
            {
                'subject_code': self.subject.subject_code.lower(),
                'subject_name': 'Duplicate Legacy Subject',
                'classroom': self.other_classroom.pk,
                'teacher': self.other_teacher.pk,
            },
            content_type='application/json',
        )
        self.assertEqual(duplicate_same_org_subject.status_code, 400)
        self.assertIn('subject_code', duplicate_same_org_subject.json())

        # Quick Setup can also reuse codes owned by another organization.
        quick_setup = self.client.post(
            reverse('class-management-quick-setup'),
            {
                'classroom': {
                    'organization': self.other_organization.pk,
                    'room_code': 'ROOM-SHARED-QS',
                    'building': 'West Wing',
                    'capacity': 35,
                },
                'cameras': [
                    {'camera_name': 'Front Cam', 'position': 'front'},
                ],
                'subject': {
                    'subject_code': 'IT-SHARED-QS',
                    'subject_name': 'Shared Quick Subject',
                    'teacher': self.other_teacher.pk,
                },
            },
            content_type='application/json',
        )
        self.assertEqual(quick_setup.status_code, 201, quick_setup.json())

        # Search and list remain strictly scoped to each organization.
        other_rooms = self.client.get(
            reverse('classroom-list'), {'search': self.classroom.room_code},
        ).json()['results']
        self.assertEqual([item['id'] for item in other_rooms], [shared_room.json()['id']])
        other_subjects = self.client.get(
            reverse('subject-list'), {'search': self.subject.subject_code},
        ).json()['results']
        self.assertEqual([item['id'] for item in other_subjects], [shared_subject.json()['id']])

        self.client.force_login(self.org_admin)
        own_rooms = self.client.get(
            reverse('classroom-list'), {'search': self.classroom.room_code},
        ).json()['results']
        self.assertEqual([item['id'] for item in own_rooms], [self.classroom.pk])
        own_subjects = self.client.get(
            reverse('subject-list'), {'search': self.subject.subject_code},
        ).json()['results']
        self.assertEqual([item['id'] for item in own_subjects], [self.subject.pk])

        # Renaming a room to a code owned by another org succeeds; duplicating within own org fails.
        other_extra = Classroom.objects.create(
            organization=self.other_organization,
            room_code='EXTRA-ROOM',
        )
        Classroom.objects.create(
            organization=self.organization,
            room_code='RENAME-TARGET',
        )
        self.client.force_login(other_admin)
        rename_ok = self.client.patch(
            reverse('classroom-detail', args=[other_extra.pk]),
            {'room_code': 'rename-target'},
            content_type='application/json',
        )
        self.assertEqual(rename_ok.status_code, 200, rename_ok.json())
        self.assertEqual(rename_ok.json()['room_code'], 'RENAME-TARGET')

        rename_dup = self.client.patch(
            reverse('classroom-detail', args=[other_extra.pk]),
            {'room_code': self.classroom.room_code.lower()},
            content_type='application/json',
        )
        self.assertEqual(rename_dup.status_code, 400)
        self.assertIn('room_code', rename_dup.json())

        # Archiving Org B's shared room leaves Org A's room active and still blocks Org B duplicates.
        archived = self.client.delete(reverse('classroom-detail', args=[shared_room.json()['id']]))
        self.assertEqual(archived.status_code, 204)
        self.classroom.refresh_from_db()
        self.assertFalse(self.classroom.is_archived)
        dup_while_archived = self.client.post(
            reverse('classroom-list'),
            {
                'organization': self.other_organization.pk,
                'room_code': self.classroom.room_code,
                'building': 'New Wing',
                'capacity': 25,
            },
            content_type='application/json',
        )
        self.assertEqual(dup_while_archived.status_code, 400)
        self.assertIn('room_code', dup_while_archived.json())
        restored = self.client.post(reverse('classroom-restore', args=[shared_room.json()['id']]))
        self.assertEqual(restored.status_code, 200)

    def test_two_organizations_run_isolated_sessions_in_same_room_code(self):
        other_room = Classroom.objects.create(
            organization=self.other_organization,
            room_code=self.classroom.room_code,
        )
        other_subject = Subject.objects.create(
            classroom=other_room,
            teacher=self.other_teacher,
            subject_code=self.subject.subject_code,
            subject_name='Second School Same Code',
        )
        pres_a = Presentation.objects.create(
            user=self.teacher, title='Deck A', file_name='a.pdf',
            file_path='/tmp/a.pdf', processing_status=Presentation.ProcessingStatus.READY,
            total_slides=1,
        )
        pres_b = Presentation.objects.create(
            user=self.other_teacher, title='Deck B', file_name='b.pdf',
            file_path='/tmp/b.pdf', processing_status=Presentation.ProcessingStatus.READY,
            total_slides=1,
        )
        pres_a.slides.create(slide_number=1, slide_title='Slide 1')
        pres_b.slides.create(slide_number=1, slide_title='Slide 1')

        self.client.force_login(self.teacher)
        start_a = self.client.post(
            reverse('session-list'),
            {'subject': self.subject.pk, 'presentation': pres_a.pk, 'cameras': []},
            content_type='application/json',
        )
        self.assertEqual(start_a.status_code, 201, start_a.json())

        self.client.force_login(self.other_teacher)
        start_b = self.client.post(
            reverse('session-list'),
            {'subject': other_subject.pk, 'presentation': pres_b.pk, 'cameras': []},
            content_type='application/json',
        )
        self.assertEqual(start_b.status_code, 201, start_b.json())
        self.assertEqual(start_b.json()['classroom'], self.classroom.room_code)
        self.assertEqual(start_b.json()['subject_code'], self.subject.subject_code)

        # Each teacher sees only their own organization's session.
        sessions_b = self.client.get(reverse('session-list')).json()['results']
        self.assertEqual([item['id'] for item in sessions_b], [start_b.json()['id']])

        self.client.force_login(self.teacher)
        sessions_a = self.client.get(reverse('session-list')).json()['results']
        self.assertEqual([item['id'] for item in sessions_a], [start_a.json()['id']])

    def test_camera_list_supports_search_within_organization_scope(self):
        second_room = Classroom.objects.create(
            organization=self.organization,
            room_code='LAB-305',
            building='Science Wing',
        )
        cam_front = Camera.objects.create(
            classroom=self.classroom,
            camera_name='Main Board Front',
            ip_address='192.168.10.60',
            position=Camera.Position.FRONT,
            status=Camera.Status.ACTIVE,
        )
        cam_left = Camera.objects.create(
            classroom=second_room,
            camera_name='Side Wall Left',
            ip_address='192.168.10.61',
            position=Camera.Position.LEFT,
            status=Camera.Status.ACTIVE,
        )
        Camera.objects.create(
            classroom=self.other_classroom,
            camera_name='Main Board Front',
            ip_address='192.168.10.60',
            position=Camera.Position.FRONT,
            status=Camera.Status.ACTIVE,
        )

        self.client.force_login(self.org_admin)
        by_name = self.client.get(reverse('camera-list'), {'search': 'Main Board'}).json()['results']
        by_ip = self.client.get(reverse('camera-list'), {'search': '10.61'}).json()['results']
        by_room = self.client.get(reverse('camera-list'), {'search': 'LAB-305'}).json()['results']
        by_position = self.client.get(reverse('camera-list'), {'search': 'left'}).json()['results']

        self.assertEqual([item['id'] for item in by_name], [cam_front.pk])
        self.assertEqual([item['id'] for item in by_ip], [cam_left.pk])
        self.assertEqual([item['id'] for item in by_room], [cam_left.pk])
        self.assertEqual([item['id'] for item in by_position], [cam_left.pk])

    def test_classrooms_cameras_and_subjects_support_table_filters_and_sorting(self):
        empty_room = Classroom.objects.create(
            organization=self.organization,
            room_code='AAA-100',
            building='Alpha Hall',
            capacity=20,
        )
        cam_only_room = Classroom.objects.create(
            organization=self.organization,
            room_code='ZZZ-900',
            building='Zeta Hall',
            capacity=60,
        )
        cam_with_ip = Camera.objects.create(
            classroom=self.classroom,
            camera_name='Alpha Front',
            ip_address='192.168.10.50',
            position=Camera.Position.FRONT,
            status=Camera.Status.ACTIVE,
        )
        cam_missing_ip = Camera.objects.create(
            classroom=cam_only_room,
            camera_name='Zeta Left',
            ip_address=None,
            position=Camera.Position.LEFT,
            status=Camera.Status.INACTIVE,
        )
        second_teacher = User.objects.create_user(
            username='second.teacher',
            password='Password123!',
            first_name='Zara',
            last_name='Instructor',
            organization=self.organization,
            role=User.Role.TEACHER,
            status=User.Status.ACTIVE,
        )
        second_subject = Subject.objects.create(
            classroom=empty_room,
            teacher=second_teacher,
            subject_code='ZZ-999',
            subject_name='Zeta Robotics',
        )
        # Re-create truly empty room since empty_room now has second_subject (so empty_room needs camera).
        truly_empty = Classroom.objects.create(
            organization=self.organization,
            room_code='MMM-500',
            building='Middle Hall',
            capacity=30,
        )

        self.client.force_login(self.org_admin)

        ready_rooms = self.client.get(reverse('classroom-list'), {'readiness': 'ready'}).json()['results']
        needs_cam = self.client.get(reverse('classroom-list'), {'readiness': 'camera'}).json()['results']
        needs_subj = self.client.get(reverse('classroom-list'), {'readiness': 'subject'}).json()['results']
        needs_setup = self.client.get(reverse('classroom-list'), {'readiness': 'setup'}).json()['results']
        rooms_desc = self.client.get(reverse('classroom-list'), {'ordering': '-room_code'}).json()['results']

        self.assertEqual([r['id'] for r in ready_rooms], [self.classroom.pk])
        self.assertEqual([r['id'] for r in needs_cam], [empty_room.pk])
        self.assertEqual([r['id'] for r in needs_subj], [cam_only_room.pk])
        self.assertEqual([r['id'] for r in needs_setup], [truly_empty.pk])
        self.assertEqual(rooms_desc[0]['room_code'], 'ZZZ-900')
        self.assertEqual(rooms_desc[-1]['room_code'], 'AAA-100')

        missing_ip_cams = self.client.get(reverse('camera-list'), {'ip_state': 'missing'}).json()['results']
        set_ip_cams = self.client.get(reverse('camera-list'), {'ip_state': 'set'}).json()['results']
        room_cams = self.client.get(
            reverse('camera-list'),
            {'classroom': cam_only_room.pk, 'position': 'left', 'status': 'inactive'},
        ).json()['results']
        cams_desc = self.client.get(reverse('camera-list'), {'ordering': '-camera_name'}).json()['results']

        self.assertEqual([c['id'] for c in missing_ip_cams], [cam_missing_ip.pk])
        self.assertEqual([c['id'] for c in set_ip_cams], [cam_with_ip.pk])
        self.assertEqual([c['id'] for c in room_cams], [cam_missing_ip.pk])
        self.assertEqual([c['id'] for c in cams_desc], [cam_missing_ip.pk, cam_with_ip.pk])

        by_room_subjs = self.client.get(
            reverse('subject-list'),
            {'classroom': empty_room.pk, 'teacher': second_teacher.pk},
        ).json()['results']
        subjs_desc = self.client.get(reverse('subject-list'), {'ordering': '-subject_code'}).json()['results']

        self.assertEqual([s['id'] for s in by_room_subjs], [second_subject.pk])
        self.assertEqual(subjs_desc[0]['id'], second_subject.pk)
        self.assertEqual(subjs_desc[-1]['id'], self.subject.pk)
