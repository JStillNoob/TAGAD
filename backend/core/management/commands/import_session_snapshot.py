import json
import uuid
from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.dateparse import parse_date, parse_datetime

from core.models import (
    Camera,
    ClassroomSession,
    EngagementAlert,
    EngagementSummary,
    Presentation,
    PresentationSlide,
    SessionCamera,
    SlideEvent,
    Subject,
    User,
)


def _parse_dt(value):
    if not value:
        return None
    parsed = parse_datetime(value)
    if parsed is None:
        raise CommandError(f'Invalid ISO datetime value in snapshot: {value!r}')
    return parsed


class Command(BaseCommand):
    help = (
        'Import one or more exported classroom session snapshots (preserving original '
        'dates, timestamps, slide events, summaries, and alerts) into a target user '
        'and subject without overwriting existing records.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            'snapshot_path',
            help='Path to the JSON snapshot file (e.g. core/fixtures/beta_session_44.json).',
        )
        parser.add_argument(
            '--username',
            required=True,
            help='Username of the target teacher or org admin who will own the imported session(s).',
        )
        parser.add_argument(
            '--subject-code',
            default='',
            help='Target subject code in the user organization. Optional if the user has only one subject.',
        )
        parser.add_argument(
            '--organization-code',
            default='',
            help='Optional organization code if needed to disambiguate subjects.',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Import even if a session with the same start timestamp already exists for this subject/user.',
        )

    def _resolve_user(self, username):
        user = User.objects.select_related('organization').filter(username__iexact=username.strip()).first()
        if user is None:
            raise CommandError(f'User "{username}" was not found.')
        if not user.organization_id:
            raise CommandError(f'User "{user.username}" does not belong to an organization.')
        return user

    def _resolve_subject(self, user, subject_code, org_code):
        qs = Subject.objects.select_related('classroom', 'classroom__organization').filter(
            classroom__organization=user.organization,
            archived_at__isnull=True,
            classroom__archived_at__isnull=True,
        )
        if org_code:
            qs = qs.filter(classroom__organization__organization_code__iexact=org_code.strip())
        if subject_code:
            match = qs.filter(subject_code__iexact=subject_code.strip()).order_by('pk').first()
            if match is None:
                available = list(qs.values_list('subject_code', flat=True).distinct()[:15])
                raise CommandError(
                    f'Subject "{subject_code}" not found in {user.organization.organization_code}. '
                    f'Available subjects: {", ".join(available) or "none"}.'
                )
            return match

        teacher_subjects = list(qs.filter(teacher=user).order_by('pk'))
        if len(teacher_subjects) == 1:
            return teacher_subjects[0]
        all_subjects = list(qs.order_by('pk'))
        if len(all_subjects) == 1:
            return all_subjects[0]
        codes = [s.subject_code for s in (teacher_subjects or all_subjects)[:15]]
        raise CommandError(
            'Multiple subjects exist; specify --subject-code. '
            f'Available: {", ".join(codes) or "none"}.'
        )

    def _ensure_presentation(self, user, pres_data):
        title = (pres_data.get('title') or 'Imported Presentation').strip()
        file_name = (pres_data.get('file_name') or f'{title}.pptx').strip()
        slides_data = pres_data.get('slides') or []
        total_slides = int(pres_data.get('total_slides') or len(slides_data) or 1)

        existing = (
            Presentation.objects.filter(
                user=user,
                title__iexact=title,
                archived_at__isnull=True,
            )
            .prefetch_related('slides')
            .order_by('pk')
            .first()
        )
        if existing is not None:
            slide_map = {s.slide_number: s for s in existing.slides.all()}
            missing = [
                PresentationSlide(
                    presentation=existing,
                    slide_number=int(item['slide_number']),
                    slide_title=(item.get('slide_title') or f"Slide {item['slide_number']}")[:150],
                )
                for item in slides_data
                if int(item['slide_number']) not in slide_map
            ]
            if missing:
                PresentationSlide.objects.bulk_create(missing)
                slide_map = {s.slide_number: s for s in existing.slides.all()}
            return existing, slide_map

        file_ext = Path(file_name).suffix.lstrip('.').lower()
        file_type = file_ext if file_ext in ('pdf', 'pptx', 'ppt') else 'pptx'
        presentation = Presentation.objects.create(
            user=user,
            request_id=uuid.uuid4(),
            title=title[:150],
            file_name=file_name[:255],
            file_path=f'presentations/imported/{uuid.uuid4().hex[:10]}_{file_name[:120]}',
            file_type=file_type,
            processing_status=Presentation.ProcessingStatus.READY,
            total_slides=total_slides,
        )
        created_slides = PresentationSlide.objects.bulk_create([
            PresentationSlide(
                presentation=presentation,
                slide_number=int(item['slide_number']),
                slide_title=(item.get('slide_title') or f"Slide {item['slide_number']}")[:150],
            )
            for item in slides_data
        ])
        slide_map = {s.slide_number: s for s in created_slides}
        return presentation, slide_map

    def _import_single(self, user, subject, camera_by_pos, fallback_camera, entry, *, force=False):
        started_at = _parse_dt(entry['started_at'])
        ended_at = _parse_dt(entry.get('ended_at'))
        prepared_at = _parse_dt(entry.get('prepared_at')) or started_at
        session_date = parse_date(entry['session_date'])
        if session_date is None:
            raise CommandError(f'Invalid session_date: {entry.get("session_date")!r}')

        if not force:
            duplicate = ClassroomSession.objects.filter(
                user=user,
                subject=subject,
                started_at=started_at,
                archived_at__isnull=True,
            ).first()
            if duplicate is not None:
                self.stdout.write(
                    self.style.WARNING(
                        f'Skipped already-imported session (existing Session #{duplicate.pk}, started {started_at.isoformat()}).'
                    )
                )
                return None

        presentation, slide_map = self._ensure_presentation(user, entry['presentation'])

        raw_end_action = (entry.get('end_action') or '').strip().lower()
        end_action = (
            raw_end_action
            if raw_end_action in (ClassroomSession.EndAction.SAVE, ClassroomSession.EndAction.FINISH)
            else ''
        )

        session = ClassroomSession.objects.create(
            user=user,
            subject=subject,
            presentation=presentation,
            session_date=session_date,
            started_at=started_at,
            ended_at=ended_at,
            end_action=end_action,
        )
        ClassroomSession.objects.filter(pk=session.pk).update(prepared_at=prepared_at)

        linked_cameras = []
        for pos in entry.get('camera_positions') or ['front', 'left', 'right']:
            cam = camera_by_pos.get(pos)
            if cam is not None and cam not in linked_cameras:
                linked_cameras.append(cam)
        if not linked_cameras and fallback_camera is not None:
            linked_cameras.append(fallback_camera)
        SessionCamera.objects.bulk_create([
            SessionCamera(session=session, camera=cam) for cam in linked_cameras
        ])

        summary_count = 0
        alert_count = 0
        for ev_data in entry.get('events') or []:
            slide_num = int(ev_data['slide_number'])
            slide = slide_map.get(slide_num)
            if slide is None:
                slide = PresentationSlide.objects.create(
                    presentation=presentation,
                    slide_number=slide_num,
                    slide_title=f'Slide {slide_num}',
                )
                slide_map[slide_num] = slide

            entered_at = _parse_dt(ev_data['entered_at'])
            event = SlideEvent.objects.create(
                session=session,
                slide=slide,
                entered_at=entered_at,
                disengagement_alert_active=bool(ev_data.get('disengagement_alert_active', False)),
            )

            summaries_to_create = []
            pending_alerts = []
            for sm in ev_data.get('summaries') or []:
                cam = camera_by_pos.get(sm.get('camera_position')) or fallback_camera
                captured_at = _parse_dt(sm['captured_at'])
                obj = EngagementSummary(
                    event=event,
                    camera=cam,
                    engaged_count=int(sm['engaged_count']),
                    attentive_count=int(sm['attentive_count']),
                    confused_count=int(sm['confused_count']),
                    bored_count=int(sm['bored_count']),
                    disengaged_count=int(sm['disengaged_count']),
                    unclassified_count=int(sm.get('unclassified_count', 0)),
                    total_detected=int(sm['total_detected']),
                    average_confidence=Decimal(str(sm['average_confidence'])),
                    captured_at=captured_at,
                    ingestion_id=uuid.uuid4(),
                    schema_version=int(sm.get('schema_version', 1)),
                    pipeline_version=str(sm.get('pipeline_version', 'hierarchical-1'))[:50],
                    diagnostics=sm.get('diagnostics') or {},
                )
                summaries_to_create.append(obj)
                if sm.get('alerts'):
                    pending_alerts.append((len(summaries_to_create) - 1, sm['alerts']))

            created_summaries = EngagementSummary.objects.bulk_create(summaries_to_create)
            summary_count += len(created_summaries)

            for sm_idx, alerts_list in pending_alerts:
                summary_obj = created_summaries[sm_idx]
                for al in alerts_list:
                    alert_obj = EngagementAlert.objects.create(
                        summary=summary_obj,
                        alert_type=str(al.get('alert_type', 'high_disengagement'))[:50],
                        alert_message=str(al.get('alert_message', 'Disengagement exceeded 50%.')),
                    )
                    if al.get('created_at'):
                        EngagementAlert.objects.filter(pk=alert_obj.pk).update(
                            created_at=_parse_dt(al['created_at']),
                        )
                    alert_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Imported Session #{session.pk} ({session_date}, "{presentation.title}"): '
                f'{len(entry.get("events") or [])} slide events, {summary_count} summaries, {alert_count} alerts.'
            )
        )
        return session

    @transaction.atomic
    def handle(self, *args, **options):
        path = Path(options['snapshot_path'])
        if not path.is_file():
            # Also try relative to backend/
            alt = Path(__file__).resolve().parents[3] / path
            if alt.is_file():
                path = alt
            else:
                raise CommandError(f'Snapshot file not found: {options["snapshot_path"]}')

        try:
            payload = json.loads(path.read_text(encoding='utf-8'))
        except Exception as exc:
            raise CommandError(f'Unable to read snapshot JSON: {exc}') from exc

        entries = payload.get('sessions') if isinstance(payload, dict) and 'sessions' in payload else [payload]
        if not entries:
            raise CommandError('Snapshot file contains no sessions.')

        user = self._resolve_user(options['username'])
        subject = self._resolve_subject(user, options['subject_code'], options['organization_code'])
        room_cameras = list(
            Camera.objects.filter(classroom=subject.classroom, archived_at__isnull=True).order_by('pk')
        )
        camera_by_pos = {cam.position: cam for cam in room_cameras}
        fallback_camera = camera_by_pos.get('front') or (room_cameras[0] if room_cameras else None)

        imported = 0
        for entry in entries:
            result = self._import_single(
                user,
                subject,
                camera_by_pos,
                fallback_camera,
                entry,
                force=options['force'],
            )
            if result is not None:
                imported += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Done: {imported} session(s) imported into {user.organization.organization_code} '
                f'({subject.subject_code}, owner: {user.username}).'
            )
        )
