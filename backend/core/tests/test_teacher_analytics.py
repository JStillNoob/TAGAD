from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import (
    Camera,
    Classroom,
    ClassroomSession,
    EngagementSummary,
    Organization,
    Presentation,
    PresentationSlide,
    SlideEvent,
    Subject,
)


User = get_user_model()


class TeacherRankingTests(TestCase):
    def setUp(self):
        self.password = 'TagadPass123!'
        self.org_a = Organization.objects.create(
            organization_name='Alpha School',
            organization_code='ALPHA',
        )
        self.org_b = Organization.objects.create(
            organization_name='Beta School',
            organization_code='BETA',
        )
        self.system_admin = User.objects.create_user(
            username='sys.admin.tr',
            email='sys.tr@tagad.edu',
            password=self.password,
            role=User.Role.SYSTEM_ADMIN,
        )
        self.org_admin = User.objects.create_user(
            username='alpha.admin.tr',
            email='admin.tr@alpha.edu',
            password=self.password,
            first_name='Principal',
            last_name='Alpha',
            role=User.Role.ORG_ADMIN,
            organization=self.org_a,
        )
        self.it_admin = User.objects.create_user(
            username='alpha.it.tr',
            email='it.tr@alpha.edu',
            password=self.password,
            role=User.Role.IT_ADMIN,
            organization=self.org_a,
        )
        self.teacher_1 = User.objects.create_user(
            username='maria.cruz',
            email='maria@alpha.edu',
            password=self.password,
            first_name='Maria',
            last_name='Cruz',
            role=User.Role.TEACHER,
            organization=self.org_a,
        )
        self.teacher_2 = User.objects.create_user(
            username='jose.reyes',
            email='jose@alpha.edu',
            password=self.password,
            first_name='Jose',
            last_name='Reyes',
            role=User.Role.TEACHER,
            organization=self.org_a,
        )
        self.teacher_b = User.objects.create_user(
            username='beta.teacher',
            email='beta@beta.edu',
            password=self.password,
            first_name='Beta',
            last_name='Teacher',
            role=User.Role.TEACHER,
            organization=self.org_b,
        )

        self.room_a = Classroom.objects.create(organization=self.org_a, room_code='PS-204', building='Main')
        self.room_b = Classroom.objects.create(organization=self.org_b, room_code='B-101', building='Beta')
        self.cam_a = Camera.objects.create(
            classroom=self.room_a,
            camera_name='PS-204 Front',
            position=Camera.Position.FRONT,
            status=Camera.Status.ACTIVE,
        )
        self.cam_b = Camera.objects.create(
            classroom=self.room_b,
            camera_name='B-101 Front',
            position=Camera.Position.FRONT,
            status=Camera.Status.ACTIVE,
        )
        self.subj_math = Subject.objects.create(
            classroom=self.room_a,
            teacher=self.teacher_1,
            subject_code='GENMATH',
            subject_name='General Mathematics',
        )
        self.subj_sci = Subject.objects.create(
            classroom=self.room_a,
            teacher=self.teacher_2,
            subject_code='EARTHSCI',
            subject_name='Earth Science',
        )
        self.subj_b = Subject.objects.create(
            classroom=self.room_b,
            teacher=self.teacher_b,
            subject_code='BETA101',
            subject_name='Beta Course',
        )

        self.ppt_1, self.ppt_1_slides = self._create_deck(self.teacher_1, 'Functions Lesson 1')
        self.ppt_2, self.ppt_2_slides = self._create_deck(self.teacher_2, '  functions lesson 1 ')
        self.ppt_sci, self.ppt_sci_slides = self._create_deck(self.teacher_2, 'Plate Tectonics')
        self.ppt_b, self.ppt_b_slides = self._create_deck(self.teacher_b, 'Beta Deck')

        now = timezone.now()
        # Teacher 1: 60% then 80% on Functions Lesson 1 => 70% avg, +20% improving
        self._create_session(self.subj_math, self.teacher_1, self.ppt_1, self.cam_a, now - timedelta(days=3), 6, 4)
        self._create_session(self.subj_math, self.teacher_1, self.ppt_1, self.cam_a, now - timedelta(days=1), 8, 2)
        # Teacher 2: 90% on Functions Lesson 1, 20% on Plate Tectonics => 55% overall avg
        self._create_session(self.subj_math, self.teacher_2, self.ppt_2, self.cam_a, now - timedelta(days=2), 9, 1)
        self._create_session(self.subj_sci, self.teacher_2, self.ppt_sci, self.cam_a, now - timedelta(hours=6), 2, 8, alert=True)
        # Org B teacher: 100% (must stay isolated)
        self._create_session(self.subj_b, self.teacher_b, self.ppt_b, self.cam_b, now - timedelta(hours=2), 10, 0)

    def _create_deck(self, user, title):
        ppt = Presentation.objects.create(
            user=user,
            title=title,
            file_name='deck.pptx',
            file_path='presentations/deck.pptx',
            total_slides=1,
            processing_status=Presentation.ProcessingStatus.READY,
        )
        slide = PresentationSlide.objects.create(presentation=ppt, slide_number=1, slide_title='Slide 1')
        return ppt, [slide]

    def _create_session(self, subject, teacher, ppt, camera, started_at, engaged, disengaged, alert=False):
        session = ClassroomSession.objects.create(
            subject=subject,
            user=teacher,
            presentation=ppt,
            session_date=started_at.date(),
            started_at=started_at,
            ended_at=started_at + timedelta(minutes=45),
        )
        event = SlideEvent.objects.create(
            session=session,
            slide=ppt.slides.first(),
            entered_at=started_at,
            disengagement_alert_active=alert,
        )
        EngagementSummary.objects.create(
            event=event,
            camera=camera,
            captured_at=started_at + timedelta(seconds=3),
            average_confidence='0.90',
            engaged_count=engaged,
            attentive_count=0,
            confused_count=0,
            bored_count=0,
            disengaged_count=disengaged,
            total_detected=engaged + disengaged,
            pipeline_version='hierarchical-1',
        )
        return session

    def test_overall_and_per_pptx_teacher_ranking_and_detail(self):
        self.client.force_login(self.org_admin)

        # Overall ranking: Teacher 1 (70%) ranks #1, Teacher 2 (55%) ranks #2
        overall = self.client.get(reverse('analytics-teacher-ranking-list'))
        self.assertEqual(overall.status_code, 200)
        data = overall.json()
        self.assertEqual(data['summary']['teachers_analyzed'], 2)
        self.assertEqual(data['summary']['top_teacher']['teacher_id'], self.teacher_1.pk)
        self.assertEqual(data['summary']['needs_support_teacher']['teacher_id'], self.teacher_2.pk)
        self.assertEqual([(r['rank'], r['teacher_id'], r['average_engagement']) for r in data['results']], [
            (1, self.teacher_1.pk, 70.0),
            (2, self.teacher_2.pk, 55.0),
        ])
        self.assertEqual(data['results'][0]['improvement']['status'], 'improving')
        self.assertEqual(data['results'][0]['improvement']['change'], 20.0)

        # Per-PPTX ranking ("for this PPTX, who ranked best?"):
        # On "Functions Lesson 1", Teacher 2 got 90% -> #1, Teacher 1 got 70% -> #2!
        by_pptx = self.client.get(
            reverse('analytics-teacher-ranking-list'),
            {'presentation': 'functions lesson 1'},
        )
        self.assertEqual(by_pptx.status_code, 200)
        pptx_data = by_pptx.json()
        self.assertEqual(pptx_data['selected_presentation_title'], 'Functions Lesson 1')
        self.assertEqual([(r['rank'], r['teacher_id'], r['average_engagement']) for r in pptx_data['results']], [
            (1, self.teacher_2.pk, 90.0),
            (2, self.teacher_1.pk, 70.0),
        ])

        # Teacher detail drilldown
        detail = self.client.get(reverse('analytics-teacher-ranking-detail', args=[self.teacher_1.pk]))
        self.assertEqual(detail.status_code, 200)
        detail_data = detail.json()
        self.assertEqual(detail_data['teacher']['teacher_id'], self.teacher_1.pk)
        self.assertEqual(detail_data['progress']['status'], 'improving')
        self.assertEqual(len(detail_data['sessions']), 2)
        self.assertEqual(len(detail_data['presentations']), 1)

    def test_only_org_admin_can_access_and_tenants_are_isolated(self):
        for user in (self.teacher_1, self.it_admin, self.system_admin):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse('analytics-teacher-ranking-list')).status_code, 403)
                self.assertEqual(
                    self.client.get(reverse('analytics-teacher-ranking-detail', args=[self.teacher_1.pk])).status_code,
                    403,
                )

        # Org A admin cannot see Org B's teacher
        self.client.force_login(self.org_admin)
        listed_ids = {r['teacher_id'] for r in self.client.get(reverse('analytics-teacher-ranking-list')).json()['results']}
        self.assertNotIn(self.teacher_b.pk, listed_ids)
        self.assertEqual(
            self.client.get(reverse('analytics-teacher-ranking-detail', args=[self.teacher_b.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse('analytics-teacher-ranking-list'), {'subject': 'bad'}).status_code,
            400,
        )
