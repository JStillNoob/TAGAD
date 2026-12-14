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


class PresentationInsightsTests(TestCase):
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
            username='sys.admin',
            email='sys@tagad.edu',
            password=self.password,
            first_name='Sys',
            last_name='Admin',
            role=User.Role.SYSTEM_ADMIN,
        )
        self.org_admin = User.objects.create_user(
            username='alpha.admin',
            email='admin@alpha.edu',
            password=self.password,
            first_name='Principal',
            last_name='Alpha',
            role=User.Role.ORG_ADMIN,
            organization=self.org_a,
        )
        self.it_admin = User.objects.create_user(
            username='alpha.it',
            email='it@alpha.edu',
            password=self.password,
            first_name='Alex',
            last_name='IT',
            role=User.Role.IT_ADMIN,
            organization=self.org_a,
        )
        self.teacher_1 = User.objects.create_user(
            username='alpha.t1',
            email='t1@alpha.edu',
            password=self.password,
            first_name='Maria',
            last_name='Cruz',
            role=User.Role.TEACHER,
            organization=self.org_a,
        )
        self.teacher_2 = User.objects.create_user(
            username='alpha.t2',
            email='t2@alpha.edu',
            password=self.password,
            first_name='Jose',
            last_name='Reyes',
            role=User.Role.TEACHER,
            organization=self.org_a,
        )
        self.teacher_b = User.objects.create_user(
            username='beta.t1',
            email='t1@beta.edu',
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

        # Deck 1: "Functions Lesson 1" (uploaded by Teacher 1, reused in 2 sessions)
        self.ppt_math_1, self.math_1_slides = self._create_deck(self.teacher_1, 'Functions Lesson 1', 2)
        # Deck 2: Same title "functions lesson 1" uploaded separately by Teacher 2
        self.ppt_math_2, self.math_2_slides = self._create_deck(self.teacher_2, '  functions lesson 1 ', 2)
        # Deck 3: Different presentation with lower engagement
        self.ppt_sci, self.sci_slides = self._create_deck(self.teacher_2, 'Plate Tectonics', 2)
        # Deck 4: Different organization (must never leak to org_a)
        self.ppt_b, self.b_slides = self._create_deck(self.teacher_b, 'Beta Secret Deck', 1)

        now = timezone.now()
        # Session 1 (Deck 1): Slide 1 -> 8/10 engaged (80%), Slide 2 -> 6/10 engaged (60%) => overall 70%
        self.s1 = self._create_session_with_data(
            self.subj_math, self.teacher_1, self.ppt_math_1, self.cam_a, now - timedelta(days=2),
            [(self.math_1_slides[0], 8, 1, 1, 0, 0, False), (self.math_1_slides[1], 6, 2, 1, 1, 0, False)],
        )
        # Session 2 (Deck 1 reused): Slide 1 -> 9/10 engaged (90%), Slide 2 -> 5/10 engaged (50%, alert) => overall 70%
        self.s2 = self._create_session_with_data(
            self.subj_math, self.teacher_1, self.ppt_math_1, self.cam_a, now - timedelta(days=1),
            [(self.math_1_slides[0], 9, 1, 0, 0, 0, False), (self.math_1_slides[1], 5, 0, 0, 0, 5, True)],
        )
        # Session 3 (Deck 2, same title as Deck 1): Slide 1 -> 9/10, Slide 2 -> 7/10 => overall 80%
        self.s3 = self._create_session_with_data(
            self.subj_math, self.teacher_2, self.ppt_math_2, self.cam_a, now - timedelta(hours=6),
            [(self.math_2_slides[0], 9, 1, 0, 0, 0, False), (self.math_2_slides[1], 7, 2, 1, 0, 0, False)],
        )
        # Session 4 (Deck 3, Plate Tectonics): Slide 1 -> 3/10, Slide 2 -> 2/10 (alert) => overall 25%
        self.s4 = self._create_session_with_data(
            self.subj_sci, self.teacher_2, self.ppt_sci, self.cam_a, now - timedelta(hours=3),
            [(self.sci_slides[0], 3, 2, 2, 2, 1, False), (self.sci_slides[1], 2, 1, 1, 0, 6, True)],
        )
        # Session B (Org B)
        self.s_b = self._create_session_with_data(
            self.subj_b, self.teacher_b, self.ppt_b, self.cam_b, now - timedelta(hours=1),
            [(self.b_slides[0], 10, 0, 0, 0, 0, False)],
        )

    def _create_deck(self, user, title, num_slides):
        ppt = Presentation.objects.create(
            user=user,
            title=title,
            file_name=f'{title.strip().lower().replace(" ", "_")}.pdf',
            file_path='presentations/sample.pdf',
            total_slides=num_slides,
            processing_status=Presentation.ProcessingStatus.READY,
        )
        slides = [
            PresentationSlide.objects.create(
                presentation=ppt,
                slide_number=i,
                slide_title=f'Slide {i}',
            )
            for i in range(1, num_slides + 1)
        ]
        return ppt, slides

    def _create_session_with_data(self, subject, teacher, presentation, camera, started_at, slide_specs):
        session = ClassroomSession.objects.create(
            subject=subject,
            user=teacher,
            presentation=presentation,
            session_date=started_at.date(),
            started_at=started_at,
            ended_at=started_at + timedelta(minutes=45),
        )
        for index, (slide, eng, att, conf, bor, dis, alert) in enumerate(slide_specs):
            event = SlideEvent.objects.create(
                session=session,
                slide=slide,
                entered_at=started_at + timedelta(minutes=index * 10),
                disengagement_alert_active=alert,
            )
            EngagementSummary.objects.create(
                event=event,
                camera=camera,
                captured_at=started_at + timedelta(minutes=index * 10, seconds=3),
                average_confidence='0.90',
                engaged_count=eng,
                attentive_count=att,
                confused_count=conf,
                bored_count=bor,
                disengaged_count=dis,
                total_detected=eng + att + conf + bor + dis,
                pipeline_version='live-v1',
            )
        return session

    def test_org_admin_exact_deck_ranking_and_detail(self):
        self.client.force_login(self.org_admin)

        response = self.client.get(reverse('analytics-presentation-list'), {'group_by': 'presentation'})
        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data['group_by'], 'presentation')
        self.assertEqual(data['summary']['presentations_analyzed'], 3)
        self.assertEqual(data['summary']['total_sessions'], 4)
        # Highest is Deck 2 (80.0%), lowest is Plate Tectonics (25.0%)
        self.assertEqual(data['summary']['top_presentation']['average_engagement'], 80.0)
        self.assertEqual(data['summary']['lowest_presentation']['title'], 'Plate Tectonics')
        self.assertEqual(data['summary']['lowest_presentation']['average_engagement'], 25.0)

        results = data['results']
        self.assertEqual([r['average_engagement'] for r in results], [80.0, 70.0, 25.0])

        # Verify Deck 1 reused across 2 sessions
        deck1 = results[1]
        self.assertEqual(deck1['key'], str(self.ppt_math_1.pk))
        self.assertEqual(deck1['session_count'], 2)
        self.assertEqual(deck1['total_alerts'], 1)
        self.assertEqual(deck1['best_slide']['slide_number'], 1)
        self.assertEqual(deck1['best_slide']['engaged'], 85.0)
        self.assertEqual(deck1['lowest_slide']['slide_number'], 2)
        self.assertEqual(deck1['lowest_slide']['engaged'], 55.0)

        # Drilldown for Deck 1
        detail = self.client.get(
            reverse('analytics-presentation-detail'),
            {'group_by': 'presentation', 'key': str(self.ppt_math_1.pk)},
        )
        self.assertEqual(detail.status_code, 200)
        detail_data = detail.json()
        self.assertEqual(len(detail_data['sessions']), 2)
        self.assertEqual(len(detail_data['slides']), 2)
        self.assertEqual(detail_data['slides'][0]['engaged'], 85.0)
        self.assertEqual(detail_data['slides'][0]['session_count'], 2)
        self.assertEqual(detail_data['slides'][1]['engaged'], 55.0)

    def test_org_admin_combine_same_title_merges_matching_decks(self):
        self.client.force_login(self.org_admin)

        response = self.client.get(reverse('analytics-presentation-list'), {'group_by': 'title'})
        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data['group_by'], 'title')
        self.assertEqual(len(data['results']), 2)
        merged = data['results'][0]
        self.assertEqual(merged['deck_count'], 2)
        self.assertEqual(merged['session_count'], 3)
        # (14 + 14 + 16) / 60 = 44 / 60 = 73.3%
        self.assertEqual(merged['average_engagement'], 73.3)
        self.assertEqual(merged['high_session_engagement'], 80.0)
        self.assertEqual(merged['low_session_engagement'], 70.0)

        detail = self.client.get(
            reverse('analytics-presentation-detail'),
            {'group_by': 'title', 'key': merged['key']},
        )
        self.assertEqual(detail.status_code, 200)
        detail_data = detail.json()
        self.assertEqual(len(detail_data['sessions']), 3)
        # Slide 1 across 3 sessions: (8 + 9 + 9) / 30 = 86.7%
        self.assertEqual(detail_data['slides'][0]['engaged'], 86.7)
        self.assertEqual(detail_data['slides'][0]['session_count'], 3)

    def test_filters_and_validation_work_cleanly(self):
        self.client.force_login(self.org_admin)

        by_subject = self.client.get(
            reverse('analytics-presentation-list'),
            {'subject': self.subj_sci.pk},
        )
        self.assertEqual(by_subject.status_code, 200)
        self.assertEqual([r['title'] for r in by_subject.json()['results']], ['Plate Tectonics'])

        by_search = self.client.get(
            reverse('analytics-presentation-list'),
            {'search': 'Tectonics'},
        )
        self.assertEqual(by_search.status_code, 200)
        self.assertEqual(len(by_search.json()['results']), 1)

        bad_subject = self.client.get(reverse('analytics-presentation-list'), {'subject': 'not-an-id'})
        self.assertEqual(bad_subject.status_code, 400)

        missing_detail = self.client.get(reverse('analytics-presentation-detail'), {'key': '999999'})
        self.assertEqual(missing_detail.status_code, 404)

    def test_teacher_scoped_insights_progress_and_role_isolation(self):
        # IT Admin and System Admin remain blocked
        for user in (self.it_admin, self.system_admin):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse('analytics-presentation-list')).status_code, 403)
                self.assertEqual(
                    self.client.get(
                        reverse('analytics-presentation-detail'),
                        {'key': str(self.ppt_math_1.pk)},
                    ).status_code,
                    403,
                )

        # Teacher 1 sees only Teacher 1's own presentation & sessions (never Teacher 2's)
        self.client.force_login(self.teacher_1)
        t1_list = self.client.get(reverse('analytics-presentation-list'), {'group_by': 'presentation'})
        self.assertEqual(t1_list.status_code, 200)
        t1_data = t1_list.json()
        self.assertEqual(t1_data['scope'], 'teacher')
        self.assertEqual(t1_data['summary']['presentations_analyzed'], 1)
        self.assertEqual(t1_data['summary']['total_sessions'], 2)
        self.assertEqual([r['key'] for r in t1_data['results']], [str(self.ppt_math_1.pk)])
        self.assertEqual(t1_data['results'][0]['improvement']['first_engagement'], 70.0)
        self.assertEqual(t1_data['results'][0]['improvement']['latest_engagement'], 70.0)
        self.assertEqual(t1_data['results'][0]['improvement']['status'], 'steady')
        self.assertEqual(t1_data['progress']['sessions_analyzed'], 2)
        self.assertEqual(t1_data['progress']['status'], 'steady')
        self.assertEqual(len(t1_data['progress']['points']), 2)

        # Teacher 1 can drill down into own deck, but gets 404 for Teacher 2's deck
        t1_own_detail = self.client.get(
            reverse('analytics-presentation-detail'),
            {'group_by': 'presentation', 'key': str(self.ppt_math_1.pk)},
        )
        self.assertEqual(t1_own_detail.status_code, 200)
        self.assertEqual(len(t1_own_detail.json()['sessions']), 2)

        t1_other_detail = self.client.get(
            reverse('analytics-presentation-detail'),
            {'group_by': 'presentation', 'key': str(self.ppt_sci.pk)},
        )
        self.assertEqual(t1_other_detail.status_code, 404)

        # Verify improving trend when a later session rises significantly
        self._create_session_with_data(
            self.subj_math,
            self.teacher_1,
            self.ppt_math_1,
            self.cam_a,
            timezone.now() - timedelta(minutes=30),
            [(self.math_1_slides[0], 10, 0, 0, 0, 0, False), (self.math_1_slides[1], 8, 2, 0, 0, 0, False)],
        )
        t1_improved = self.client.get(reverse('analytics-presentation-list'), {'group_by': 'presentation'}).json()
        self.assertEqual(t1_improved['progress']['status'], 'improving')
        self.assertGreater(t1_improved['progress']['delta'], 0)
        self.assertEqual(t1_improved['results'][0]['improvement']['status'], 'improving')
        self.assertEqual(t1_improved['results'][0]['improvement']['change'], 20.0)

        # Org A admin cannot access Org B's presentation
        self.client.force_login(self.org_admin)
        org_list = self.client.get(reverse('analytics-presentation-list')).json()
        self.assertEqual(org_list['scope'], 'organization')
        listed_keys = {r['key'] for r in org_list['results']}
        self.assertNotIn(str(self.ppt_b.pk), listed_keys)
        cross_detail = self.client.get(
            reverse('analytics-presentation-detail'),
            {'group_by': 'presentation', 'key': str(self.ppt_b.pk)},
        )
        self.assertEqual(cross_detail.status_code, 404)
