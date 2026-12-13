import mimetypes
import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Case, Count, IntegerField, Q, Sum, Value, When
from django.conf import settings
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.clickjacking import xframe_options_sameorigin
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .analytics import engaged_percentage
from .billing import (
    effective_subscription_status,
    get_organization_subscription,
    session_subscription_blocker,
)
from .edge_stations import station_is_online
from .models import (
    Camera,
    CameraAvailability,
    ClassroomSession,
    EngagementSummary,
    LessonProgress,
    Presentation,
    ScheduleStation,
    SlideEvent,
)
from .lifecycle import archive_record, filter_lifecycle, restore_record
from .pagination import paginated_response
from .permissions import IsOrganizationUser
from .presentation_processing import delete_presentation_files, process_presentation
from .session_access import (
    presentations_for_update,
    presentations_for_user,
    sessions_for_user,
    session_subjects_for_user,
)
from .session_serializers import (
    ClassroomSessionSerializer,
    PresentationSerializer,
    PresentationUploadSerializer,
    SessionCreateSerializer,
    LessonRevisionSerializer,
    SessionEndSerializer,
    SessionSlideSerializer,
)
from .session_lifecycle import (
    cancel_preparation, end_meeting, locked_meeting, save_progress,
    start_meeting, validate_revision,
)
from .session_preparation import expire_prepared_sessions
from .views import _log_activity


class PresentationListCreateView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        presentations = filter_lifecycle(
            presentations_for_user(request.user),
            request.query_params.get('lifecycle'),
        ).order_by('-uploaded_at', '-pk')
        search = request.query_params.get('search', '').strip()
        if search:
            presentations = presentations.filter(
                Q(title__icontains=search) | Q(file_name__icontains=search),
            )
        processing_status = request.query_params.get('status', '').strip()
        if processing_status:
            presentations = presentations.filter(processing_status=processing_status)
        return paginated_response(
            request,
            presentations,
            lambda page: PresentationSerializer(page, many=True).data,
        )

    def post(self, request):
        serializer = PresentationUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request_id = serializer.validated_data['request_id']
        existing = Presentation.objects.filter(
            user=request.user,
            request_id=request_id,
        ).first()
        if existing:
            return Response(PresentationSerializer(existing).data)
        upload = serializer.validated_data['file']
        presentation = Presentation(
            user=request.user,
            request_id=request_id,
            title=serializer.validated_data['title'],
            file_name=upload.name,
            file_path=upload,
            file_type=upload.presentation_file_type,
        )
        try:
            presentation.save()
        except IntegrityError:
            if presentation.file_path:
                presentation.file_path.delete(save=False)
            existing = Presentation.objects.filter(
                user=request.user,
                request_id=request_id,
            ).first()
            if existing:
                return Response(PresentationSerializer(existing).data)
            raise
        process_presentation(presentation)
        _log_activity(request, f'Uploaded presentation {presentation.pk} ({presentation.title}).')
        return Response(
            PresentationSerializer(presentation).data,
            status=status.HTTP_201_CREATED,
        )


class PresentationDetailView(APIView):
    permission_classes = [IsOrganizationUser]

    def get_object(self, request, pk):
        return get_object_or_404(presentations_for_user(request.user), pk=pk)

    def get(self, request, pk):
        return Response(PresentationSerializer(self.get_object(request, pk)).data)

    def delete(self, request, pk):
        with transaction.atomic():
            presentation = get_object_or_404(
                presentations_for_update(request.user),
                pk=pk,
            )
            if presentation.sessions.filter(ended_at__isnull=True).exists():
                raise serializers.ValidationError({
                    'detail': 'End the active classroom session before archiving this presentation.',
                })
            if presentation.lessons.exclude(state=LessonProgress.State.COMPLETED).exists():
                raise serializers.ValidationError({'detail': 'Finish the saved lesson before archiving its presentation.'})
            if presentation.sessions.exists():
                if archive_record(presentation, request.user):
                    _log_activity(
                        request,
                        f'Archived presentation {presentation.pk} ({presentation.title}).',
                    )
            else:
                delete_presentation_files(presentation)
                description = f'Deleted unused presentation {presentation.pk} ({presentation.title}).'
                presentation.delete()
                _log_activity(request, description)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PresentationRestoreView(APIView):
    permission_classes = [IsOrganizationUser]

    def post(self, request, pk):
        with transaction.atomic():
            presentation = get_object_or_404(
                presentations_for_update(request.user),
                pk=pk,
            )
            if restore_record(presentation):
                _log_activity(
                    request,
                    f'Restored presentation {presentation.pk} ({presentation.title}).',
                )
        return Response(PresentationSerializer(presentation).data)


class PresentationRetryView(APIView):
    permission_classes = [IsOrganizationUser]

    def post(self, request, pk):
        with transaction.atomic():
            presentation = get_object_or_404(
                presentations_for_update(request.user),
                pk=pk,
            )
            if presentation.is_archived:
                raise serializers.ValidationError({
                    'detail': 'Restore this presentation before retrying it.',
                })
            if presentation.processing_status == Presentation.ProcessingStatus.READY:
                return Response(PresentationSerializer(presentation).data)
            if presentation.processing_status == Presentation.ProcessingStatus.PROCESSING:
                return Response(
                    PresentationSerializer(presentation).data,
                    status=status.HTTP_202_ACCEPTED,
                )
            if presentation.lessons.exists():
                raise serializers.ValidationError({'detail': 'This presentation belongs to lesson history. Restore its original files before continuing.'})
            presentation.processing_status = Presentation.ProcessingStatus.PROCESSING
            presentation.processing_error = ''
            presentation.save(update_fields=['processing_status', 'processing_error'])

        process_presentation(presentation)
        _log_activity(request, f'Retried presentation {presentation.pk} ({presentation.title}).')
        return Response(PresentationSerializer(presentation).data)


class PresentationFileMixin:
    permission_classes = [IsOrganizationUser]

    def get_presentation(self, request, pk):
        return get_object_or_404(presentations_for_user(request.user), pk=pk)


class PresentationSourceView(PresentationFileMixin, APIView):
    def get(self, request, pk):
        presentation = self.get_presentation(request, pk)
        if not presentation.file_path:
            raise Http404
        content_type = mimetypes.guess_type(presentation.file_name)[0] or 'application/octet-stream'
        return FileResponse(
            presentation.file_path.open('rb'),
            content_type=content_type,
            as_attachment=False,
            filename=presentation.file_name,
        )


@method_decorator(xframe_options_sameorigin, name='dispatch')
class PresentationPreviewView(PresentationFileMixin, APIView):
    def get(self, request, pk):
        presentation = self.get_presentation(request, pk)
        preview = presentation.preview_path if presentation.file_type == Presentation.FileType.PPTX else presentation.file_path
        if presentation.processing_status != Presentation.ProcessingStatus.READY or not preview:
            raise Http404
        return FileResponse(preview.open('rb'), content_type='application/pdf')


class PresentationSlideImageView(PresentationFileMixin, APIView):
    def get(self, request, pk, slide_pk):
        presentation = self.get_presentation(request, pk)
        slide = get_object_or_404(presentation.slides, pk=slide_pk)
        if not slide.image_path:
            raise Http404
        return FileResponse(slide.image_path.open('rb'), content_type='image/png')


class SessionOptionsView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        subscription = get_organization_subscription(request.user.organization)
        blocker = session_subscription_blocker(
            request.user.organization,
            actor_role=request.user.role,
        )
        effective = effective_subscription_status(subscription) if subscription else None
        return Response({
            'simulator_enabled': bool(settings.DEBUG and settings.ENABLE_PIPELINE_SIMULATOR),
            'subscription_blocked': bool(blocker),
            'subscription_message': blocker or '',
            'subscription_past_due': bool(
                request.user.role == request.user.Role.ORG_ADMIN
                and effective == 'past_due'
            ),
        })


class CameraAvailabilitySerializer(serializers.Serializer):
    camera_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=3,
    )

    def validate_camera_ids(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError('Camera IDs must be unique.')
        return value


def _camera_availability(camera):
    if not camera.ip_address:
        return {'camera_id': camera.pk, 'state': 'uninitialized'}
    try:
        # RTSP uses port 554 on the supported VIGI cameras.
        with socket.create_connection((camera.ip_address, 554), timeout=1):
            state = 'available'
    except OSError:
        state = 'offline'
    return {'camera_id': camera.pk, 'state': state}


def _covering_keyed_stations(stations, classroom_id):
    matched = []
    for station in stations:
        assigned_ids = {room.pk for room in station.classrooms.all()}
        if not assigned_ids or classroom_id in assigned_ids:
            matched.append(station)
    return matched


class CameraAvailabilityView(APIView):
    permission_classes = [IsOrganizationUser]

    def post(self, request):
        serializer = CameraAvailabilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        camera_ids = serializer.validated_data['camera_ids']
        allowed_classrooms = session_subjects_for_user(request.user).values('classroom_id')
        cameras = list(Camera.objects.filter(
            pk__in=camera_ids,
            classroom_id__in=allowed_classrooms,
            archived_at__isnull=True,
            status=Camera.Status.ACTIVE,
        ))
        if len(cameras) != len(camera_ids):
            raise Http404
        cameras_by_id = {camera.pk: camera for camera in cameras}
        ordered = [cameras_by_id[camera_id] for camera_id in camera_ids]

        now = timezone.now()
        cutoff = now - timedelta(seconds=max(10, settings.EDGE_AVAILABILITY_TIMEOUT_SECONDS))
        fresh_reports = {}
        for report in (
            CameraAvailability.objects.filter(
                camera_id__in=camera_ids,
                station__is_active=True,
                station__organization_id=request.user.organization_id,
                checked_at__gte=cutoff,
            )
            .order_by('-checked_at', '-pk')
        ):
            existing = fresh_reports.get(report.camera_id)
            if existing is None or (existing != CameraAvailability.State.AVAILABLE and report.state == CameraAvailability.State.AVAILABLE):
                fresh_reports[report.camera_id] = report.state

        keyed_stations = list(
            ScheduleStation.objects.filter(
                organization_id=request.user.organization_id,
                is_active=True,
            )
            .exclude(key_hash='')
            .prefetch_related('classrooms'),
        )

        resolved = {}
        direct_probe = []
        for camera in ordered:
            if not camera.ip_address:
                resolved[camera.pk] = {'camera_id': camera.pk, 'state': 'uninitialized'}
            elif camera.pk in fresh_reports:
                resolved[camera.pk] = {'camera_id': camera.pk, 'state': fresh_reports[camera.pk]}
            else:
                covering = _covering_keyed_stations(keyed_stations, camera.classroom_id)
                if covering:
                    state = (
                        'checking'
                        if any(station_is_online(station, now) for station in covering)
                        else 'station_offline'
                    )
                    resolved[camera.pk] = {'camera_id': camera.pk, 'state': state}
                elif settings.ALLOW_DIRECT_CAMERA_PROBE:
                    direct_probe.append(camera)
                else:
                    resolved[camera.pk] = {'camera_id': camera.pk, 'state': 'station_offline'}

        if direct_probe:
            with ThreadPoolExecutor(max_workers=len(direct_probe)) as executor:
                for result in executor.map(_camera_availability, direct_probe):
                    resolved[result['camera_id']] = result

        return Response({'cameras': [resolved[camera.pk] for camera in ordered]})


def _session_subject_data(subject):
    return {
        'id': subject.pk,
        'code': subject.subject_code,
        'name': subject.subject_name,
        'section': subject.section,
        'academic_term_name': subject.academic_term.name if subject.academic_term_id else None,
        'classroom': {
            'id': subject.classroom_id,
            'room_code': subject.classroom.room_code,
            'building': subject.classroom.building,
        },
        'cameras': [
            {
                'id': camera.pk,
                'name': camera.camera_name,
                'ip_address': camera.ip_address,
                'position': camera.position,
                'position_label': camera.get_position_display(),
                'status': camera.status,
                'status_label': camera.get_status_display(),
            }
            for camera in subject.classroom.cameras.all()
            if camera.status == Camera.Status.ACTIVE and not camera.is_archived
        ],
    }


class SessionSubjectListView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        subjects = session_subjects_for_user(request.user).filter(
            archived_at__isnull=True,
            classroom__archived_at__isnull=True,
            classroom__organization__archived_at__isnull=True,
            classroom__organization__status='active',
            teacher__status='active',
            teacher__is_active=True,
        )
        search = request.query_params.get('search', '').strip()
        if search:
            subjects = subjects.filter(
                Q(subject_code__icontains=search)
                | Q(subject_name__icontains=search)
                | Q(section__icontains=search)
                | Q(classroom__room_code__icontains=search)
                | Q(classroom__building__icontains=search)
            )
        selected = request.query_params.get('selected', '').strip()
        if selected.isdigit() and not search:
            subjects = subjects.annotate(
                _selected_order=Case(
                    When(pk=int(selected), then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                ),
            ).order_by('_selected_order', 'subject_code', 'pk')
        else:
            subjects = subjects.order_by('subject_code', 'pk')
        return paginated_response(request, subjects, lambda page: [
            _session_subject_data(subject) for subject in page
        ])


def _attach_engagement_snapshots(page):
    items = list(page)
    session_ids = [session.pk for session in items]
    if not session_ids:
        return items
    rows = (
        EngagementSummary.objects.filter(event__session_id__in=session_ids)
        .values('event__session_id')
        .annotate(
            windows=Count('id'),
            engaged=Sum('engaged_count'),
            attentive=Sum('attentive_count'),
            confused=Sum('confused_count'),
            bored=Sum('bored_count'),
            disengaged=Sum('disengaged_count'),
        )
    )
    by_session = {}
    for row in rows:
        engaged = row['engaged'] or 0
        classified = (
            engaged
            + (row['attentive'] or 0)
            + (row['confused'] or 0)
            + (row['bored'] or 0)
            + (row['disengaged'] or 0)
        )
        by_session[row['event__session_id']] = (
            engaged_percentage(engaged, classified),
            row['windows'] or 0,
        )
    for session in items:
        average, windows = by_session.get(session.pk, (None, 0))
        session._average_engagement = average
        session._monitoring_windows = windows
    return items


class SessionListCreateView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        expire_prepared_sessions(user=request.user)
        sessions = filter_lifecycle(
            sessions_for_user(request.user),
            request.query_params.get('lifecycle'),
        )
        if request.query_params.get('owner') == 'me':
            sessions = sessions.filter(user=request.user)
        search = request.query_params.get('search', '').strip()
        if search:
            sessions = sessions.filter(
                Q(subject__subject_code__icontains=search)
                | Q(subject__subject_name__icontains=search)
                | Q(subject__classroom__room_code__icontains=search)
                | Q(presentation__title__icontains=search)
                | Q(user__username__icontains=search)
            )
        if 'lesson' in request.query_params:
            lesson_id = serializers.IntegerField(min_value=1).run_validation(request.query_params['lesson'])
            sessions = sessions.filter(lesson_id=lesson_id)
        session_status = request.query_params.get('status', '').strip()
        if session_status == 'preparing':
            sessions = sessions.filter(started_at__isnull=True, ended_at__isnull=True)
            sessions = sessions.order_by('-prepared_at', '-pk')
        elif session_status == 'ongoing':
            sessions = sessions.filter(started_at__isnull=False, ended_at__isnull=True)
            sessions = sessions.order_by('-started_at', '-pk')
        elif session_status == 'completed':
            sessions = sessions.filter(ended_at__isnull=False)
            sessions = sessions.order_by('-started_at', '-pk')
        elif session_status == 'saved':
            sessions = sessions.filter(
                ended_at__isnull=False,
                end_action=ClassroomSession.EndAction.SAVE,
            )
            sessions = sessions.order_by('-started_at', '-pk')
        else:
            sessions = sessions.filter(started_at__isnull=False)
            sessions = sessions.order_by('-started_at', '-pk')
        if 'lesson' in request.query_params:
            sessions = sessions.order_by('started_at', 'pk')
        return paginated_response(
            request,
            sessions,
            lambda page: ClassroomSessionSerializer(
                _attach_engagement_snapshots(page), many=True,
            ).data,
        )

    def post(self, request):
        expire_prepared_sessions(user=request.user)
        serializer = SessionCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                session = serializer.save()
        except IntegrityError:
            raise serializers.ValidationError({
                'detail': 'End your active session before starting another one.',
            })
        _log_activity(request, f'Started classroom session {session.pk}.')
        return Response(
            ClassroomSessionSerializer(session).data,
            status=status.HTTP_201_CREATED,
        )


class SessionPrepareView(APIView):
    permission_classes = [IsOrganizationUser]

    def post(self, request):
        expire_prepared_sessions(organization_id=request.user.organization_id)
        serializer = SessionCreateSerializer(
            data=request.data,
            context={'request': request, 'prepared': True},
        )
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                session = serializer.save()
        except IntegrityError:
            raise serializers.ValidationError({
                'detail': 'Finish or cancel your current session preparation first.',
            })
        _log_activity(request, f'Prepared classroom session {session.pk}.')
        return Response(
            ClassroomSessionSerializer(session).data,
            status=status.HTTP_201_CREATED,
        )


class OwnedSessionMixin:
    permission_classes = [IsOrganizationUser]


class SessionStartView(OwnedSessionMixin, APIView):
    def post(self, request, pk):
        expire_prepared_sessions(user=request.user)
        data = LessonRevisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        with locked_meeting(pk, user=request.user, lock_schedule=True) as session:
            was_started = bool(session.started_at)
            start_meeting(session, revision=data.validated_data.get('expected_revision'))
            if not was_started:
                _log_activity(request, f'Started classroom session {session.pk}.')
            payload = ClassroomSessionSerializer(session).data
        return Response(payload)


class SessionPreparationCancelView(OwnedSessionMixin, APIView):
    def delete(self, request, pk):
        expire_prepared_sessions(user=request.user)
        with locked_meeting(pk, user=request.user) as session:
            session_id = session.pk
            cancel_preparation(session)
            _log_activity(request, f'Cancelled classroom session preparation {session_id}.')
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionEndView(OwnedSessionMixin, APIView):
    def post(self, request, pk):
        data = SessionEndSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        with locked_meeting(pk, user=request.user) as session:
            changed = end_meeting(session, data.validated_data['action'], data.validated_data.get('expected_revision'))
            if changed:
                _log_activity(request, f'Ended classroom session {session.pk}.')
            payload = ClassroomSessionSerializer(session).data
        return Response(payload)


class SessionLifecycleView(APIView):
    permission_classes = [IsOrganizationUser]

    def get_session(self, request, pk):
        return get_object_or_404(sessions_for_user(request.user), pk=pk)

    def delete(self, request, pk):
        with locked_meeting(pk, user=request.user, owner_only=False) as session:
            if session.ended_at is None:
                raise serializers.ValidationError({'detail': 'End this classroom session before archiving it.'})
            if session.lesson_id and session.lesson.state != session.lesson.State.COMPLETED:
                raise serializers.ValidationError({'detail': 'Finish the saved lesson before archiving its meeting.'})
            if archive_record(session, request.user):
                _log_activity(request, f'Archived classroom session {session.pk}.')
        return Response(status=status.HTTP_204_NO_CONTENT)

    def post(self, request, pk):
        session = self.get_session(request, pk)
        if restore_record(session):
            _log_activity(request, f'Restored classroom session {session.pk}.')
        return Response(ClassroomSessionSerializer(session).data)


class SessionEnterSlideView(OwnedSessionMixin, APIView):
    def post(self, request, pk):
        data = SessionSlideSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        with locked_meeting(pk, user=request.user) as session:
            if session.ended_at:
                raise serializers.ValidationError({'detail': 'This session has already ended.'})
            if session.started_at is None:
                raise serializers.ValidationError({'detail': 'Start the session before changing slides.'})
            slide = get_object_or_404(
                session.presentation.slides,
                pk=data.validated_data['slide'],
            )
            current_event = session.slide_events.order_by('-entered_at', '-pk').first()
            if current_event and current_event.slide_id == slide.pk:
                return Response({
                    'id': current_event.pk, 'created': False,
                    'lesson_revision': session.lesson.revision if session.lesson_id else None,
                })
            if session.lesson_id:
                validate_revision(session.lesson, data.validated_data.get('expected_revision'))
            event = SlideEvent.objects.create(
                session=session,
                slide=slide,
                entered_at=timezone.now(),
            )
            if session.lesson_id:
                session.lesson.last_slide = slide
                save_progress(session.lesson)
        return Response(
            {'id': event.pk, 'created': True, 'lesson_revision': session.lesson.revision if session.lesson_id else None},
            status=status.HTTP_201_CREATED,
        )
