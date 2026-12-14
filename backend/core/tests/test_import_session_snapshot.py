from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from core.analytics import build_session_analytics
from core.models import (
    Camera,
    Classroom,
    ClassroomSession,
    EngagementAlert,
    EngagementSummary,
    Organization,
    SlideEvent,
    Subject,
    User,
)
from core.presentation_analytics import build_presentation_insights


class ImportSessionSnapshotTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(
            organization_name='Live Demo School',
            organization_code='DEMO01',
        )
        self.teacher = User.objects.create_user(
            username='demo.teacher',
            email='demo.teacher@example.com',
            password='StrongPassword!42',
            first_name='Demo',
            last_name='Teacher',
            role=User.Role.TEACHER,
            organization=self.org,
        )
        self.room = Classroom.objects.create(
            organization=self.org,
            room_code='PS-204',
            building='Main',
        )
        for pos, label in (
            (Camera.Position.FRONT, 'PS-204 Front'),
            (Camera.Position.LEFT, 'PS-204 Left'),
            (Camera.Position.RIGHT, 'PS-204 Right'),
        ):
            Camera.objects.create(
                classroom=self.room,
                camera_name=label,
                position=pos,
                status=Camera.Status.ACTIVE,
            )
        self.subject = Subject.objects.create(
            classroom=self.room,
            teacher=self.teacher,
            subject_code='IT21',
            subject_name='Information Assurance',
        )

    def test_imports_beta_session_44_and_demo_showcase_idempotently(self):
        out = StringIO()
        call_command(
            'import_session_snapshot',
            'core/fixtures/beta_session_44.json',
            username=self.teacher.username,
            subject_code=self.subject.subject_code,
            stdout=out,
        )
        self.assertEqual(ClassroomSession.objects.count(), 1)
        beta = ClassroomSession.objects.get()
        self.assertEqual(beta.session_date.isoformat(), '2026-11-04')
        self.assertEqual(beta.user_id, self.teacher.pk)
        self.assertEqual(beta.subject_id, self.subject.pk)
        self.assertEqual(beta.presentation.title, "Immersion student's orientation 2025")
        self.assertEqual(SlideEvent.objects.filter(session=beta).count(), 66)
        self.assertEqual(EngagementSummary.objects.filter(event__session=beta).count(), 1821)
        self.assertEqual(EngagementAlert.objects.filter(summary__event__session=beta).count(), 9)

        # Running a second time skips safely without duplicating
        call_command(
            'import_session_snapshot',
            'core/fixtures/beta_session_44.json',
            username=self.teacher.username,
            subject_code=self.subject.subject_code,
            stdout=StringIO(),
        )
        self.assertEqual(ClassroomSession.objects.count(), 1)

        # Now import the 3 realistic demo showcase sessions
        call_command(
            'import_session_snapshot',
            'core/fixtures/demo_showcase_sessions.json',
            username=self.teacher.username,
            subject_code=self.subject.subject_code,
            stdout=StringIO(),
        )
        self.assertEqual(ClassroomSession.objects.count(), 4)

        # Verify analytics & presentation insights across all 4 imported sessions
        beta_analytics = build_session_analytics(beta)
        self.assertTrue(beta_analytics['has_data'])
        self.assertEqual(beta_analytics['summary']['students_detected'], 33)

        insights = build_presentation_insights(self.org, group_by='presentation')
        self.assertEqual(insights['summary']['presentations_analyzed'], 3)
        self.assertEqual(insights['summary']['total_sessions'], 4)
        self.assertEqual(insights['progress']['status'], 'improving')
        self.assertGreater(insights['progress']['delta'], 0)

        sec_deck = next(
            row for row in insights['results']
            if row['title'] == 'Web Security & Threat Modeling'
        )
        self.assertEqual(sec_deck['session_count'], 2)
        self.assertIsNotNone(sec_deck['improvement'])
        self.assertEqual(sec_deck['improvement']['status'], 'improving')
        self.assertGreater(sec_deck['improvement']['change'], 10.0)
