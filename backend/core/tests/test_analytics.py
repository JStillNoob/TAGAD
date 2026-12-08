from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ..models import (
    Classroom,
    ClassroomSession,
    EngagementSummary,
    Organization,
    Presentation,
    PresentationSlide,
    SlideEvent,
    Subject,
    SystemLog,
    User,
)


class AnalyticsTests(TestCase):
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
            role=User.Role.SYSTEM_ADMIN,
        )
        self.org_admin = User.objects.create_user(
            username='org.admin',
            organization=self.organization,
            role=User.Role.ORG_ADMIN,
        )
        self.teacher = User.objects.create_user(
            username='teacher.one',
            first_name='Terry',
            last_name='Teacher',
            organization=self.organization,
            role=User.Role.TEACHER,
        )
        self.colleague = User.objects.create_user(
            username='teacher.two',
            organization=self.organization,
            role=User.Role.TEACHER,
        )
        self.other_teacher = User.objects.create_user(
            username='teacher.other',
            organization=self.other_organization,
            role=User.Role.TEACHER,
        )
        self.classroom = Classroom.objects.create(
            organization=self.organization,
            room_code='ROOM-101',
        )
        self.other_classroom = Classroom.objects.create(
            organization=self.other_organization,
            room_code='ROOM-201',
        )
        self.subject = Subject.objects.create(
            classroom=self.classroom,
            teacher=self.teacher,
            subject_code='IT-301',
            subject_name='Data Structures',
        )
        self.colleague_subject = Subject.objects.create(
            classroom=self.classroom,
            teacher=self.colleague,
            subject_code='IT-302',
            subject_name='Databases',
        )
        self.other_subject = Subject.objects.create(
            classroom=self.other_classroom,
            teacher=self.other_teacher,
            subject_code='IT-401',
            subject_name='Networks',
        )
        self.presentation = Presentation.objects.create(
            user=self.teacher,
            title='Trees',
            file_name='trees.pdf',
            processing_status=Presentation.ProcessingStatus.READY,
            total_slides=2,
        )
        self.slide_one = PresentationSlide.objects.create(
            presentation=self.presentation,
            slide_number=1,
            slide_title='Introduction to Trees',
        )
        self.slide_two = PresentationSlide.objects.create(
            presentation=self.presentation,
            slide_number=2,
            slide_title='Binary Search Trees',
        )
        self.started_at = timezone.now().replace(microsecond=0) - timedelta(hours=1)
        self.session = ClassroomSession.objects.create(
            user=self.teacher,
            subject=self.subject,
            presentation=self.presentation,
            session_date=timezone.localdate(),
            started_at=self.started_at,
            ended_at=self.started_at + timedelta(minutes=15),
        )
        self.event_one = SlideEvent.objects.create(
            session=self.session,
            slide=self.slide_one,
            entered_at=self.started_at,
        )
        self.event_two = SlideEvent.objects.create(
            session=self.session,
            slide=self.slide_two,
            entered_at=self.started_at + timedelta(minutes=5),
        )
        self.event_three = SlideEvent.objects.create(
            session=self.session,
            slide=self.slide_one,
            entered_at=self.started_at + timedelta(minutes=10),
        )
        EngagementSummary.objects.create(
            event=self.event_one,
            engaged_count=8,
            attentive_count=1,
            confused_count=1,
            total_detected=10,
            average_confidence='90.00',
        )
        EngagementSummary.objects.create(
            event=self.event_two,
            engaged_count=2,
            attentive_count=1,
            confused_count=6,
            bored_count=1,
            total_detected=10,
            average_confidence='80.00',
        )
        EngagementSummary.objects.create(
            event=self.event_three,
            engaged_count=5,
            attentive_count=3,
            confused_count=1,
            disengaged_count=1,
            total_detected=10,
            average_confidence='100.00',
        )

    def create_session(self, user, subject, *, minutes_ago=120, ended=True):
        presentation = Presentation.objects.create(
            user=user,
            title=f'{subject.subject_code} Slides',
            file_name='slides.pdf',
            processing_status=Presentation.ProcessingStatus.READY,
            total_slides=1,
        )
        slide = PresentationSlide.objects.create(
            presentation=presentation,
            slide_number=1,
            slide_title='Overview',
        )
        started = timezone.now().replace(microsecond=0) - timedelta(minutes=minutes_ago)
        session = ClassroomSession.objects.create(
            user=user,
            subject=subject,
            presentation=presentation,
            session_date=timezone.localdate(started),
            started_at=started,
            ended_at=started + timedelta(minutes=10) if ended else None,
        )
        SlideEvent.objects.create(session=session, slide=slide, entered_at=started)
        return session

    def test_session_list_is_role_scoped_and_includes_ongoing_sessions(self):
        colleague_session = self.create_session(self.colleague, self.colleague_subject)
        foreign_session = self.create_session(self.other_teacher, self.other_subject)
        ongoing = self.create_session(self.teacher, self.subject, minutes_ago=5, ended=False)

        self.client.force_login(self.teacher)
        teacher_ids = [
            item['id'] for item in self.client.get(reverse('analytics-session-list')).json()['results']
        ]
        self.client.force_login(self.org_admin)
        org_ids = {
            item['id'] for item in self.client.get(reverse('analytics-session-list')).json()['results']
        }
        self.client.force_login(self.system_admin)
        system_response = self.client.get(reverse('analytics-session-list'))

        self.assertEqual(teacher_ids, [ongoing.pk, self.session.pk])
        self.assertEqual(org_ids, {self.session.pk, ongoing.pk, colleague_session.pk})
        self.assertEqual(system_response.status_code, 403)

    def test_analytics_aggregates_revisited_slides_duration_and_engagement(self):
        previous = self.create_session(self.teacher, self.subject, minutes_ago=180)
        previous_event = previous.slide_events.get()
        EngagementSummary.objects.create(
            event=previous_event,
            engaged_count=4,
            attentive_count=6,
            total_detected=10,
            average_confidence='70.00',
        )
        incompatible = self.create_session(self.teacher, self.subject, minutes_ago=120)
        EngagementSummary.objects.create(
            event=incompatible.slide_events.get(),
            engaged_count=9,
            attentive_count=1,
            total_detected=10,
            average_confidence='95.00',
            pipeline_version='simulator-1',
        )
        for _ in range(2):
            EngagementSummary.objects.create(
                event=self.event_three,
                total_detected=1,
                unclassified_count=1,
                average_confidence='0.00',
            )
        self.client.force_login(self.teacher)

        response = self.client.get(reverse('session-analytics', args=[self.session.pk]))

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['has_data'])
        self.assertEqual(payload['data_source'], {
            'type': 'pipeline',
            'label': 'Pipeline results',
            'pipeline_versions': ['legacy'],
            'official': True,
            'notice': 'Official pipeline analytics.',
        })
        self.assertEqual(payload['data_quality']['level'], 'limited')
        self.assertEqual(payload['session']['duration_seconds'], 900)
        self.assertEqual(payload['session']['slides_covered'], 2)
        self.assertEqual(payload['summary']['students_detected'], 10)
        self.assertEqual(payload['summary']['total_detections'], 32)
        self.assertEqual(payload['summary']['unclassified_detections'], 2)
        self.assertEqual(payload['summary']['monitoring_windows'], 5)
        self.assertEqual(payload['summary']['classification_coverage'], 93.8)
        self.assertEqual(payload['summary']['average_engagement'], 50.0)
        self.assertEqual(payload['summary']['average_confidence'], 90.0)
        self.assertEqual(payload['summary']['engagement_change'], 10.0)
        self.assertEqual(payload['summary']['comparison_session_id'], previous.pk)
        self.assertEqual(payload['distribution'], {
            'engaged': 50.0,
            'attentive': 16.7,
            'confused': 26.7,
            'bored': 3.3,
            'disengaged': 3.3,
        })
        slides = {item['slide_number']: item for item in payload['slides']}
        self.assertEqual(slides[1]['duration_seconds'], 600)
        self.assertEqual(slides[1]['engaged'], 65.0)
        self.assertEqual(slides[1]['disengaged'], 5.0)
        self.assertEqual(slides[2]['duration_seconds'], 300)
        self.assertEqual(slides[2]['confused'], 60.0)
        self.assertEqual(payload['insights']['highest_engagement']['slide_number'], 1)
        self.assertEqual(payload['insights']['most_confusion']['slide_number'], 2)
        self.assertIn('Slide 2 (Binary Search Trees) had 60.0% confusion.', payload['insights']['recommendation'])
        categories = [item['category'] for item in payload['insights']['recommendations']]
        self.assertEqual(categories, ['confusion', 'pacing', 'strength', 'trend'])

    def test_session_without_engagement_returns_truthful_no_data_payload(self):
        empty_session = self.create_session(self.teacher, self.subject)
        self.client.force_login(self.teacher)

        response = self.client.get(reverse('session-analytics', args=[empty_session.pk]))

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload['has_data'])
        self.assertEqual(payload['data_source']['type'], 'none')
        self.assertEqual(payload['data_quality']['level'], 'insufficient')
        self.assertEqual(payload['summary']['total_detections'], 0)
        self.assertIsNone(payload['summary']['average_engagement'])
        self.assertFalse(payload['slides'][0]['has_data'])
        self.assertIsNone(payload['slides'][0]['engaged'])
        self.assertIsNone(payload['insights'])

    def test_analytics_identifies_simulated_and_historical_mixed_results(self):
        simulator_session = self.create_session(self.teacher, self.subject)
        simulator_event = simulator_session.slide_events.get()
        EngagementSummary.objects.create(
            event=simulator_event,
            engaged_count=5,
            total_detected=5,
            average_confidence='80.00',
            pipeline_version='simulator-1',
        )
        self.client.force_login(self.teacher)

        simulated = self.client.get(
            reverse('session-analytics', args=[simulator_session.pk]),
        ).json()
        self.assertEqual(simulated['data_source']['type'], 'simulator')
        self.assertFalse(simulated['data_source']['official'])
        self.assertEqual(simulated['data_quality']['level'], 'insufficient')
        self.assertIsNone(simulated['insights'])

        EngagementSummary.objects.create(
            event=simulator_event,
            attentive_count=5,
            total_detected=5,
            average_confidence='80.00',
            pipeline_version='historical-pipeline-1',
        )
        mixed = self.client.get(
            reverse('session-analytics', args=[simulator_session.pk]),
        ).json()

        self.assertEqual(mixed['data_source']['type'], 'mixed')
        self.assertEqual(mixed['data_quality']['level'], 'insufficient')
        self.assertIsNone(mixed['insights'])
        self.assertEqual(
            mixed['data_source']['pipeline_versions'],
            ['historical-pipeline-1', 'simulator-1'],
        )

    def test_good_quality_requires_volume_coverage_and_confidence(self):
        quality_session = self.create_session(self.teacher, self.subject)
        event = quality_session.slide_events.get()
        for _ in range(20):
            EngagementSummary.objects.create(
                event=event,
                engaged_count=5,
                attentive_count=3,
                total_detected=10,
                unclassified_count=2,
                average_confidence='80.00',
                pipeline_version='quality-pipeline-1',
            )
        self.client.force_login(self.teacher)

        payload = self.client.get(
            reverse('session-analytics', args=[quality_session.pk]),
        ).json()

        self.assertEqual(payload['data_quality']['level'], 'good')
        self.assertEqual(payload['summary']['monitoring_windows'], 20)
        self.assertEqual(payload['summary']['classification_coverage'], 80.0)
        self.assertIsNotNone(payload['insights'])

    def test_teacher_cannot_access_another_teachers_analytics_or_csv(self):
        foreign_session = self.create_session(self.other_teacher, self.other_subject)
        self.client.force_login(self.teacher)

        detail = self.client.get(reverse('session-analytics', args=[foreign_session.pk]))
        csv_response = self.client.get(reverse('session-analytics-csv', args=[foreign_session.pk]))

        self.assertEqual(detail.status_code, 404)
        self.assertEqual(csv_response.status_code, 404)

    def test_csv_download_contains_real_slide_data_and_is_logged(self):
        self.client.force_login(self.teacher)

        response = self.client.get(reverse('session-analytics-csv', args=[self.session.pk]))

        content = response.content.decode('utf-8')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn(f'attachment; filename="analytics-session-{self.session.pk}.csv"', response['Content-Disposition'])
        self.assertIn('Slide,Topic,Timestamp,Duration Seconds,Detected,Unclassified,Engaged %,Attentive %,Confused %,Bored %,Disengaged %,Average Confidence %', content)
        self.assertIn('1,Introduction to Trees', content)
        self.assertIn('2,Binary Search Trees', content)
        self.assertTrue(SystemLog.objects.filter(
            user=self.teacher,
            activity=f'Downloaded analytics CSV for classroom session {self.session.pk}.',
        ).exists())

    def test_analytics_endpoints_require_authentication(self):
        list_response = self.client.get(reverse('analytics-session-list'))
        detail_response = self.client.get(reverse('session-analytics', args=[self.session.pk]))
        csv_response = self.client.get(reverse('session-analytics-csv', args=[self.session.pk]))

        self.assertIn(list_response.status_code, (401, 403))
        self.assertIn(detail_response.status_code, (401, 403))
        self.assertIn(csv_response.status_code, (401, 403))


class RecommendationEngineTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(
            organization_name='Tagad University',
            organization_code='TAGAD-REC',
        )
        self.teacher = User.objects.create_user(
            username='rec.teacher',
            organization=self.organization,
            role=User.Role.TEACHER,
        )
        self.classroom = Classroom.objects.create(
            organization=self.organization,
            room_code='REC-101',
        )
        self.subject = Subject.objects.create(
            classroom=self.classroom,
            teacher=self.teacher,
            subject_code='CS-201',
            subject_name='Algorithms',
        )
        self.client.force_login(self.teacher)

    def create_monitored_session(
        self,
        slide_specs,
        *,
        minutes_ago=60,
        windows_per_slide=5,
        unclassified_per_window=0,
    ):
        presentation = Presentation.objects.create(
            user=self.teacher,
            title='Algorithms Deck',
            file_name='algorithms.pdf',
            processing_status=Presentation.ProcessingStatus.READY,
            total_slides=len(slide_specs),
        )
        started = timezone.now().replace(microsecond=0) - timedelta(minutes=minutes_ago)
        total_seconds = sum(spec.get('duration_seconds', 120) for spec in slide_specs)
        session = ClassroomSession.objects.create(
            user=self.teacher,
            subject=self.subject,
            presentation=presentation,
            session_date=timezone.localdate(started),
            started_at=started,
            ended_at=started + timedelta(seconds=total_seconds),
        )
        cursor = started
        for index, spec in enumerate(slide_specs, start=1):
            slide = PresentationSlide.objects.create(
                presentation=presentation,
                slide_number=index,
                slide_title=spec.get('title', f'Topic {index}'),
            )
            event = SlideEvent.objects.create(
                session=session,
                slide=slide,
                entered_at=cursor,
            )
            cursor += timedelta(seconds=spec.get('duration_seconds', 120))
            counts = spec['counts']
            classified_total = sum(counts.values())
            for _ in range(spec.get('windows', windows_per_slide)):
                EngagementSummary.objects.create(
                    event=event,
                    engaged_count=counts.get('engaged', 0),
                    attentive_count=counts.get('attentive', 0),
                    confused_count=counts.get('confused', 0),
                    bored_count=counts.get('bored', 0),
                    disengaged_count=counts.get('disengaged', 0),
                    unclassified_count=unclassified_per_window,
                    total_detected=classified_total + unclassified_per_window,
                    average_confidence='85.00',
                    pipeline_version='pipeline-test-1',
                )
        return session

    def fetch_insights(self, session):
        response = self.client.get(reverse('session-analytics', args=[session.pk]))
        self.assertEqual(response.status_code, 200)
        return response.json()['insights']

    def test_confusion_boredom_and_disengagement_rules_trigger_with_expected_metadata(self):
        session = self.create_monitored_session([
            {
                'title': 'Warmup Demo',
                'duration_seconds': 180,
                'counts': {'engaged': 70, 'attentive': 20, 'confused': 5, 'bored': 5},
            },
            {
                'title': 'Dynamic Programming',
                'duration_seconds': 240,
                'counts': {'engaged': 35, 'attentive': 25, 'confused': 28, 'bored': 6, 'disengaged': 6},
            },
            {
                'title': 'Proof Derivation',
                'duration_seconds': 180,
                'counts': {'engaged': 30, 'attentive': 25, 'confused': 5, 'bored': 30, 'disengaged': 10},
            },
            {
                'title': 'Recurrence Summary',
                'duration_seconds': 180,
                'counts': {'engaged': 25, 'attentive': 25, 'confused': 5, 'bored': 5, 'disengaged': 40},
            },
        ])

        insights = self.fetch_insights(session)
        recs = insights['recommendations']

        self.assertEqual(len(recs), 4)
        self.assertEqual(
            [item['category'] for item in recs],
            ['confusion', 'disengagement', 'boredom', 'strength'],
        )
        self.assertEqual(recs[0]['severity'], 'high')
        self.assertEqual(recs[0]['focus_label'], 'Clarify concept')
        self.assertEqual(recs[0]['slide_number'], 2)
        self.assertEqual(recs[0]['slide_title'], 'Dynamic Programming')
        self.assertEqual(recs[0]['metric_label'], '28.0% confused · 4m')

        self.assertEqual(recs[1]['severity'], 'high')
        self.assertEqual(recs[1]['focus_label'], 'Reset attention')
        self.assertEqual(recs[1]['slide_number'], 4)
        self.assertEqual(recs[1]['metric_label'], '40.0% disengaged · 3m')

        self.assertEqual(recs[2]['severity'], 'medium')
        self.assertEqual(recs[2]['focus_label'], 'Tighten pacing')
        self.assertEqual(recs[2]['slide_number'], 3)
        self.assertEqual(recs[2]['metric_label'], '30.0% bored · 3m')

        self.assertEqual(recs[3]['severity'], 'positive')
        self.assertEqual(recs[3]['focus_label'], 'Keep doing')
        self.assertEqual(recs[3]['slide_number'], 1)
        self.assertEqual(recs[3]['metric_label'], '90.0% positive focus')

        self.assertEqual(
            insights['recommendation'],
            f"{recs[0]['summary']} {recs[0]['action']}",
        )

    def test_values_just_below_warning_thresholds_return_steady_fallback(self):
        session = self.create_monitored_session([
            {
                'title': 'Overview',
                'duration_seconds': 360,
                'counts': {'engaged': 36, 'attentive': 20, 'confused': 14, 'bored': 15, 'disengaged': 15},
            },
            {
                'title': 'Examples',
                'duration_seconds': 240,
                'counts': {'engaged': 40, 'attentive': 22, 'confused': 10, 'bored': 24, 'disengaged': 4},
            },
            {
                'title': 'Practice',
                'duration_seconds': 240,
                'counts': {'engaged': 40, 'attentive': 22, 'confused': 10, 'bored': 4, 'disengaged': 24},
            },
        ])

        insights = self.fetch_insights(session)
        recs = insights['recommendations']

        self.assertEqual([item['category'] for item in recs], ['steady', 'strength'])
        self.assertEqual(recs[0]['focus_label'], 'Maintain pace')
        self.assertIsNone(recs[0]['slide_number'])
        self.assertEqual(recs[1]['slide_number'], 2)
        self.assertNotIn('confusion was highest', insights['recommendation'].lower())

    def test_long_low_focus_slide_triggers_pacing_rule_without_other_thresholds(self):
        session = self.create_monitored_session([
            {
                'title': 'Long Well-Engaged Demo',
                'duration_seconds': 420,
                'counts': {'engaged': 55, 'attentive': 20, 'confused': 10, 'bored': 10, 'disengaged': 5},
            },
            {
                'title': 'Dense Reading Block',
                'duration_seconds': 380,
                'counts': {'engaged': 22, 'attentive': 20, 'confused': 14, 'bored': 22, 'disengaged': 22},
            },
        ])

        insights = self.fetch_insights(session)
        recs = insights['recommendations']

        self.assertEqual([item['category'] for item in recs], ['pacing', 'strength'])
        self.assertEqual(recs[0]['severity'], 'medium')
        self.assertEqual(recs[0]['focus_label'], 'Split slide')
        self.assertEqual(recs[0]['slide_number'], 2)
        self.assertEqual(recs[0]['metric_label'], '6m 20s · 42.0% positive focus')
        self.assertEqual(recs[1]['slide_number'], 1)

    def test_session_trend_handles_improvement_decline_and_steady_changes(self):
        self.create_monitored_session(
            [{
                'title': 'Baseline',
                'duration_seconds': 180,
                'counts': {'engaged': 50, 'attentive': 30, 'confused': 10, 'bored': 5, 'disengaged': 5},
            }],
            minutes_ago=240,
        )
        improved = self.create_monitored_session(
            [{
                'title': 'Improved',
                'duration_seconds': 180,
                'counts': {'engaged': 62, 'attentive': 23, 'confused': 5, 'bored': 5, 'disengaged': 5},
            }],
            minutes_ago=180,
        )
        steady = self.create_monitored_session(
            [{
                'title': 'Steady',
                'duration_seconds': 180,
                'counts': {'engaged': 63, 'attentive': 22, 'confused': 5, 'bored': 5, 'disengaged': 5},
            }],
            minutes_ago=120,
        )
        declined = self.create_monitored_session(
            [{
                'title': 'Declined',
                'duration_seconds': 180,
                'counts': {'engaged': 52, 'attentive': 33, 'confused': 5, 'bored': 5, 'disengaged': 5},
            }],
            minutes_ago=60,
        )

        improved_trend = [r for r in self.fetch_insights(improved)['recommendations'] if r['category'] == 'trend'][0]
        steady_trend = [r for r in self.fetch_insights(steady)['recommendations'] if r['category'] == 'trend'][0]
        declined_trend = [r for r in self.fetch_insights(declined)['recommendations'] if r['category'] == 'trend'][0]

        self.assertEqual(improved_trend['severity'], 'positive')
        self.assertEqual(improved_trend['metric_label'], '+12.0% vs previous session')
        self.assertEqual(steady_trend['severity'], 'neutral')
        self.assertEqual(steady_trend['metric_label'], '+1.0% vs previous session')
        self.assertEqual(declined_trend['severity'], 'medium')
        self.assertEqual(declined_trend['metric_label'], '-11.0% vs previous session')
        self.assertNotIn('flagged slides above', declined_trend['action'])

    def test_flagged_slide_is_not_labeled_as_strength_and_list_caps_at_four(self):
        single_flagged = self.create_monitored_session([
            {
                'title': '',
                'duration_seconds': 180,
                'counts': {'engaged': 55, 'attentive': 15, 'confused': 30},
            },
        ])
        single_insights = self.fetch_insights(single_flagged)
        self.assertEqual([r['category'] for r in single_insights['recommendations']], ['confusion'])
        self.assertTrue(single_insights['recommendations'][0]['summary'].startswith('Slide 1 had 30.0% confusion.'))

        self.create_monitored_session(
            [{
                'title': 'Earlier Baseline',
                'duration_seconds': 120,
                'counts': {'engaged': 80, 'attentive': 10, 'confused': 5, 'bored': 5},
            }],
            minutes_ago=120,
        )
        overloaded = self.create_monitored_session(
            [
                {
                    'title': 'Confusing Concept',
                    'duration_seconds': 180,
                    'counts': {'engaged': 30, 'attentive': 20, 'confused': 35, 'bored': 10, 'disengaged': 5},
                },
                {
                    'title': 'Boring Lecture',
                    'duration_seconds': 180,
                    'counts': {'engaged': 25, 'attentive': 20, 'confused': 5, 'bored': 40, 'disengaged': 10},
                },
                {
                    'title': 'Disengaged Activity',
                    'duration_seconds': 180,
                    'counts': {'engaged': 20, 'attentive': 20, 'confused': 5, 'bored': 15, 'disengaged': 40},
                },
                {
                    'title': 'Long Slow Slide',
                    'duration_seconds': 420,
                    'counts': {'engaged': 20, 'attentive': 20, 'confused': 10, 'bored': 25, 'disengaged': 25},
                },
                {
                    'title': 'Best Demo',
                    'duration_seconds': 120,
                    'counts': {'engaged': 75, 'attentive': 15, 'confused': 5, 'bored': 5},
                },
            ],
            minutes_ago=30,
        )
        overloaded_insights = self.fetch_insights(overloaded)
        self.assertEqual(len(overloaded_insights['recommendations']), 4)
        self.assertEqual(
            [r['category'] for r in overloaded_insights['recommendations']],
            ['confusion', 'disengagement', 'boredom', 'trend'],
        )

    def test_insufficient_data_quality_withholds_recommendations(self):
        few_windows = self.create_monitored_session(
            [{
                'title': 'Short Sample',
                'duration_seconds': 120,
                'counts': {'engaged': 10, 'confused': 90},
                'windows': 4,
            }],
            minutes_ago=90,
        )
        low_coverage = self.create_monitored_session(
            [{
                'title': 'Low Coverage',
                'duration_seconds': 120,
                'counts': {'engaged': 1, 'confused': 3},
                'windows': 5,
            }],
            minutes_ago=45,
            unclassified_per_window=10,
        )

        self.assertIsNone(self.fetch_insights(few_windows))
        self.assertIsNone(self.fetch_insights(low_coverage))
