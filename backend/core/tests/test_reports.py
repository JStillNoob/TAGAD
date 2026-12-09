import tempfile
from datetime import timedelta

import pymupdf
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import (
    Classroom,
    ClassroomSession,
    EngagementSummary,
    Organization,
    Presentation,
    PresentationSlide,
    Report,
    SlideEvent,
    Subject,
    SystemLog,
    User,
)


class ReportTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_directory.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.media_directory.cleanup)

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
        self.other_subject = Subject.objects.create(
            classroom=self.other_classroom,
            teacher=self.other_teacher,
            subject_code='IT-401',
            subject_name='Networks',
        )
        self.session = self.create_session(self.teacher, self.subject)
        self.other_session = self.create_session(self.other_teacher, self.other_subject)

    def create_session(self, user, subject, *, ended=True):
        presentation = Presentation.objects.create(
            user=user,
            title=f'{subject.subject_code} Presentation',
            file_name='lecture.pdf',
            processing_status=Presentation.ProcessingStatus.READY,
            total_slides=1,
        )
        slide = PresentationSlide.objects.create(
            presentation=presentation,
            slide_number=1,
            slide_title='Introduction to Data',
        )
        started = timezone.now().replace(microsecond=0) - timedelta(minutes=15)
        session = ClassroomSession.objects.create(
            user=user,
            subject=subject,
            presentation=presentation,
            session_date=timezone.localdate(started),
            started_at=started,
            ended_at=started + timedelta(minutes=10) if ended else None,
        )
        event = SlideEvent.objects.create(session=session, slide=slide, entered_at=started)
        if ended:
            EngagementSummary.objects.create(
                event=event,
                engaged_count=8,
                attentive_count=1,
                confused_count=1,
                total_detected=10,
                average_confidence='92.50',
            )
        return session

    def generate(self, session=None, report_type='pdf'):
        return self.client.post(
            reverse('report-list-create'),
            {'session': (session or self.session).pk, 'report_type': report_type},
            content_type='application/json',
        )

    def response_bytes(self, response):
        content = b''.join(response.streaming_content)
        response.close()
        return content

    def test_pdf_generation_creates_polished_valid_report_and_metadata(self):
        self.client.force_login(self.teacher)

        response = self.generate()

        self.assertEqual(response.status_code, 201)
        report = Report.objects.get(pk=response.json()['id'])
        self.assertEqual(report.report_type, 'pdf')
        self.assertTrue(default_storage.exists(report.report_path))
        with default_storage.open(report.report_path, 'rb') as report_file:
            content = report_file.read()
        self.assertTrue(content.startswith(b'%PDF-'))
        document = pymupdf.open(stream=content, filetype='pdf')
        page_count = len(document)
        text = ''.join(page.get_text() for page in document)
        document.close()
        self.assertEqual(page_count, 2)
        self.assertIn('TAGAD', text)
        self.assertIn('Post-Lesson Engagement Report', text)
        self.assertIn('IT-301 - Data Structures', text)
        self.assertIn('Engagement Distribution', text)
        self.assertIn('Slide-by-Slide Breakdown', text)
        self.assertIn('Source: Pipeline results', text)
        self.assertIn('Quality: Insufficient', text)
        self.assertIn('UNCLASSIFIED', text)
        self.assertIn('PEAK DETECTIONS', text)
        self.assertIn('one camera sample', text)
        self.assertIn('CLASSIFIED COVERAGE', text)
        self.assertIn('INSIGHTS WITHHELD', text)
        self.assertNotIn('Teaching Recommendations', text)
        self.assertTrue(SystemLog.objects.filter(
            user=self.teacher,
            activity=f'Generated PDF report for classroom session {self.session.pk}.',
        ).exists())

    def test_csv_generation_and_download_contain_raw_analytics(self):
        self.client.force_login(self.teacher)

        created = self.generate(report_type='csv')
        report = Report.objects.get(pk=created.json()['id'])
        downloaded = self.client.get(reverse('report-download', args=[report.pk]))
        content = self.response_bytes(downloaded).decode('utf-8')

        self.assertEqual(created.status_code, 201)
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded['Content-Type'], 'text/csv')
        self.assertIn('it-301-', downloaded['Content-Disposition'])
        self.assertIn('engagement-data.csv', downloaded['Content-Disposition'])
        self.assertIn('Slide,Topic,Timestamp,Duration Seconds,Detected', content)
        self.assertIn('Data Source,Source Notice,Pipeline Versions,Data Quality', content)
        self.assertIn('Pipeline results,Official pipeline analytics.,legacy,Insufficient', content)
        self.assertIn('1,Introduction to Data', content)
        self.assertIn('Detection Scope', content)
        self.assertIn('Peak count in one camera sample', content)

    def test_simulated_pdf_and_csv_are_marked_not_official(self):
        EngagementSummary.objects.filter(event__session=self.session).update(
            pipeline_version='simulator-1',
        )
        self.client.force_login(self.teacher)

        pdf_response = self.generate(report_type='pdf')
        pdf_report = Report.objects.get(pk=pdf_response.json()['id'])
        with default_storage.open(pdf_report.report_path, 'rb') as report_file:
            document = pymupdf.open(stream=report_file.read(), filetype='pdf')
        pdf_text = ''.join(page.get_text() for page in document)
        document.close()

        csv_response = self.generate(report_type='csv')
        csv_report = Report.objects.get(pk=csv_response.json()['id'])
        with default_storage.open(csv_report.report_path, 'rb') as report_file:
            csv_text = report_file.read().decode('utf-8')

        self.assertEqual(pdf_response.status_code, 201)
        self.assertEqual(csv_response.status_code, 201)
        self.assertIn('SIMULATION - NOT OFFICIAL', pdf_text)
        self.assertIn('Development simulation', pdf_text)
        self.assertIn('Development simulation', csv_text)
        self.assertIn('not official classroom analytics', csv_text)

    def test_list_and_options_are_role_scoped(self):
        own_report = Report.objects.create(
            session=self.session,
            generated_by=self.teacher,
            report_type='pdf',
            report_path='reports/own.pdf',
        )
        foreign_report = Report.objects.create(
            session=self.other_session,
            generated_by=self.other_teacher,
            report_type='pdf',
            report_path='reports/foreign.pdf',
        )
        self.client.force_login(self.teacher)
        teacher_reports = self.client.get(reverse('report-list-create')).json()['results']
        teacher_options = self.client.get(reverse('report-options')).json()['results']
        self.client.force_login(self.org_admin)
        org_reports = self.client.get(reverse('report-list-create')).json()['results']
        self.client.force_login(self.system_admin)
        system_response = self.client.get(reverse('report-list-create'))

        self.assertEqual([item['id'] for item in teacher_reports], [own_report.pk])
        self.assertEqual([item['id'] for item in teacher_options], [self.session.pk])
        self.assertEqual([item['id'] for item in org_reports], [own_report.pk])
        self.assertEqual(system_response.status_code, 403)

    def test_generation_rejects_foreign_ongoing_and_invalid_types(self):
        ongoing = self.create_session(self.teacher, self.subject, ended=False)
        self.client.force_login(self.teacher)

        foreign = self.generate(self.other_session)
        unfinished = self.generate(ongoing)
        invalid_type = self.generate(report_type='docx')

        self.assertEqual(foreign.status_code, 400)
        self.assertIn('session', foreign.json())
        self.assertEqual(unfinished.status_code, 400)
        self.assertIn('session', unfinished.json())
        self.assertEqual(invalid_type.status_code, 400)
        self.assertIn('report_type', invalid_type.json())
        self.assertEqual(Report.objects.count(), 0)

    def test_report_download_is_scoped_and_missing_file_returns_404(self):
        report = Report.objects.create(
            session=self.other_session,
            generated_by=self.other_teacher,
            report_type='pdf',
            report_path='reports/missing.pdf',
        )
        self.client.force_login(self.teacher)
        foreign = self.client.get(reverse('report-download', args=[report.pk]))
        self.client.force_login(self.system_admin)
        missing = self.client.get(reverse('report-download', args=[report.pk]))

        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(missing.status_code, 403)

    def test_report_endpoints_require_authentication(self):
        list_response = self.client.get(reverse('report-list-create'))
        options_response = self.client.get(reverse('report-options'))
        create_response = self.generate()

        self.assertIn(list_response.status_code, (401, 403))
        self.assertIn(options_response.status_code, (401, 403))
        self.assertIn(create_response.status_code, (401, 403))

    def test_pdf_includes_teaching_recommendations_section_when_quality_is_sufficient(self):
        presentation = Presentation.objects.create(
            user=self.teacher,
            title='Trees Deep Dive',
            file_name='trees-deep-dive.pdf',
            processing_status=Presentation.ProcessingStatus.READY,
            total_slides=3,
        )
        slide_one = PresentationSlide.objects.create(
            presentation=presentation,
            slide_number=1,
            slide_title='Live Tree Demo',
        )
        slide_two = PresentationSlide.objects.create(
            presentation=presentation,
            slide_number=2,
            slide_title='AVL Rotations',
        )
        slide_three = PresentationSlide.objects.create(
            presentation=presentation,
            slide_number=3,
            slide_title='Balancing Recap',
        )
        started = timezone.now().replace(microsecond=0) - timedelta(minutes=30)
        sufficient_session = ClassroomSession.objects.create(
            user=self.teacher,
            subject=self.subject,
            presentation=presentation,
            session_date=timezone.localdate(started),
            started_at=started,
            ended_at=started + timedelta(minutes=14),
        )
        event_one = SlideEvent.objects.create(
            session=sufficient_session,
            slide=slide_one,
            entered_at=started,
        )
        event_two = SlideEvent.objects.create(
            session=sufficient_session,
            slide=slide_two,
            entered_at=started + timedelta(minutes=3),
        )
        event_three = SlideEvent.objects.create(
            session=sufficient_session,
            slide=slide_three,
            entered_at=started + timedelta(minutes=10),
        )
        for _ in range(2):
            EngagementSummary.objects.create(
                event=event_one,
                engaged_count=7,
                attentive_count=2,
                confused_count=1,
                total_detected=10,
                average_confidence='90.00',
                pipeline_version='pipeline-pdf-1',
            )
            EngagementSummary.objects.create(
                event=event_two,
                engaged_count=2,
                attentive_count=1,
                confused_count=6,
                bored_count=1,
                total_detected=10,
                average_confidence='85.00',
                pipeline_version='pipeline-pdf-1',
            )
            EngagementSummary.objects.create(
                event=event_three,
                engaged_count=3,
                attentive_count=2,
                confused_count=1,
                disengaged_count=4,
                total_detected=10,
                average_confidence='84.00',
                pipeline_version='pipeline-pdf-1',
            )

        self.client.force_login(self.teacher)
        response = self.generate(session=sufficient_session, report_type='pdf')

        self.assertEqual(response.status_code, 201)
        report = Report.objects.get(pk=response.json()['id'])
        with default_storage.open(report.report_path, 'rb') as report_file:
            document = pymupdf.open(stream=report_file.read(), filetype='pdf')
        pages = [page.get_text() for page in document]
        document.close()

        self.assertEqual(len(pages), 3)
        self.assertIn('KEY INSIGHTS', pages[0])
        self.assertIn('Slide 2 (AVL Rotations) had 60.0% confusion.', pages[0])

        rec_page = ' '.join(pages[1].split())
        self.assertIn('Teaching Recommendations', rec_page)
        self.assertIn('SLIDE 2 | CLARIFY CONCEPT | 60.0% confused · 7m', rec_page)
        self.assertIn('Slide 2 (AVL Rotations) had 60.0% confusion.', rec_page)
        self.assertIn(
            'Next session: Break the concept into a step-by-step worked example and pause for a quick comprehension check.',
            rec_page,
        )
        self.assertIn('SLIDE 3 | RESET ATTENTION | 40.0% disengaged · 4m', rec_page)
        self.assertIn('SLIDE 2 | SPLIT SLIDE | 7m · 30.0% positive focus', rec_page)
        self.assertIn('SLIDE 1 | KEEP DOING | 90.0% positive focus', rec_page)
        self.assertIn('Slide-by-Slide Breakdown', pages[2])

    def test_report_filters_summary_options_search_and_inline_pdf_preview(self):
        older_subject = Subject.objects.create(
            classroom=self.classroom,
            teacher=self.teacher,
            subject_code='IT-309',
            subject_name='Operating Systems',
        )
        older_session = self.create_session(self.teacher, older_subject)
        older_date = timezone.localdate() - timedelta(days=10)
        ClassroomSession.objects.filter(pk=older_session.pk).update(session_date=older_date)
        older_session.refresh_from_db()

        self.client.force_login(self.teacher)
        pdf_created = self.generate(session=self.session, report_type='pdf').json()
        csv_created = self.generate(session=older_session, report_type='csv').json()

        summary_response = self.client.get(reverse('report-summary'))
        self.assertEqual(summary_response.status_code, 200)
        self.assertEqual(summary_response.json(), {
            'total': 2,
            'pdf_count': 1,
            'csv_count': 1,
            'latest_session_date': self.session.session_date.isoformat(),
        })

        only_pdf = self.client.get(reverse('report-list-create'), {'report_type': 'pdf'}).json()
        self.assertEqual([item['id'] for item in only_pdf['results']], [pdf_created['id']])

        by_search = self.client.get(reverse('report-list-create'), {'search': 'Operating'}).json()
        self.assertEqual([item['id'] for item in by_search['results']], [csv_created['id']])

        by_date = self.client.get(
            reverse('report-list-create'),
            {'date_from': older_date.isoformat(), 'date_to': older_date.isoformat()},
        ).json()
        self.assertEqual([item['id'] for item in by_date['results']], [csv_created['id']])

        self.assertEqual(
            self.client.get(reverse('report-list-create'), {'report_type': 'docx'}).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(reverse('report-list-create'), {'date_from': 'bad-date'}).status_code,
            400,
        )

        options_search = self.client.get(reverse('report-options'), {'search': 'IT-309'}).json()
        self.assertEqual([item['id'] for item in options_search['results']], [older_session.pk])

        options_selected = self.client.get(reverse('report-options'), {'selected': older_session.pk}).json()
        self.assertEqual(options_selected['results'][0]['id'], older_session.pk)

        inline_pdf = self.client.get(reverse('report-download', args=[pdf_created['id']]), {'inline': '1'})
        self.assertEqual(inline_pdf.status_code, 200)
        self.assertEqual(inline_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(inline_pdf['Content-Disposition'].startswith('inline;'))
        inline_pdf.close()

        default_pdf = self.client.get(reverse('report-download', args=[pdf_created['id']]))
        self.assertTrue(default_pdf['Content-Disposition'].startswith('attachment;'))
        default_pdf.close()

        inline_csv = self.client.get(reverse('report-download', args=[csv_created['id']]), {'inline': '1'})
        self.assertTrue(inline_csv['Content-Disposition'].startswith('attachment;'))
        inline_csv.close()
