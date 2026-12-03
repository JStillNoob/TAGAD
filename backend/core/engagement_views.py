import base64
import binascii
import random
from datetime import timedelta
from math import isfinite
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .edge_stations import (
    authenticate_pipeline_request,
    probe_cameras_for_station,
    station_allows_camera,
    station_allows_session,
    station_classroom_ids,
    touch_station,
)
from .engagement_pipeline import (
    CATEGORIES,
    SIMULATOR_PIPELINE_VERSION,
    ingest_engagement,
    summary_payload,
)
from .models import (
    Camera,
    CameraAvailability,
    CameraWorkerStatus,
    ClassroomSession,
    ScheduleStation,
    ScheduleStationSignal,
    SessionCamera,
    SlideEvent,
)
from .permissions import IsOrganizationUser
from .session_access import sessions_for_user
from .scheduled_sessions import lock_organization
from .session_preparation import expire_prepared_sessions


class EngagementCountsSerializer(serializers.Serializer):
    engaged = serializers.IntegerField(min_value=0)
    attentive = serializers.IntegerField(min_value=0)
    confused = serializers.IntegerField(min_value=0)
    bored = serializers.IntegerField(min_value=0)
    disengaged = serializers.IntegerField(min_value=0)


class DiagnosticRawStateCountsSerializer(serializers.Serializer):
    engaged = serializers.IntegerField(min_value=0)
    confused = serializers.IntegerField(min_value=0)
    bored = serializers.IntegerField(min_value=0)
    looking_away = serializers.IntegerField(min_value=0)
    drowsy = serializers.IntegerField(min_value=0)


class DiagnosticAttentionCountsSerializer(serializers.Serializer):
    higher_attention = serializers.IntegerField(min_value=0)
    lower_attention = serializers.IntegerField(min_value=0)
    not_ready = serializers.IntegerField(min_value=0)


class DiagnosticConfidenceSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=('probability', 'decision_margin'))
    samples = serializers.IntegerField(min_value=0)
    average = serializers.FloatField(min_value=0, allow_null=True)

    def validate(self, attrs):
        if (attrs['samples'] == 0) != (attrs['average'] is None):
            raise serializers.ValidationError(
                'Average must be null exactly when there are no samples.',
            )
        return attrs


class StageDiagnosticsSerializer(serializers.Serializer):
    schema_version = serializers.IntegerField(min_value=1, max_value=1)
    raw_state_counts = DiagnosticRawStateCountsSerializer()
    attention_counts = DiagnosticAttentionCountsSerializer()
    attention_ready_tracks = serializers.IntegerField(min_value=0)
    state_confidence = DiagnosticConfidenceSerializer()
    attention_confidence = DiagnosticConfidenceSerializer()
    track_expirations = serializers.IntegerField(min_value=0)

    def validate(self, attrs):
        raw_total = sum(attrs['raw_state_counts'].values())
        attention = attrs['attention_counts']
        attention_total = sum(attention.values())
        ready_total = attention['higher_attention'] + attention['lower_attention']
        if attrs['state_confidence']['kind'] != 'probability':
            raise serializers.ValidationError({'state_confidence': 'Expected probability.'})
        if (
            attrs['state_confidence']['average'] is not None
            and attrs['state_confidence']['average'] > 1
        ):
            raise serializers.ValidationError({
                'state_confidence': 'Probability average cannot exceed 1.',
            })
        if attrs['attention_confidence']['kind'] != 'decision_margin':
            raise serializers.ValidationError({
                'attention_confidence': 'Expected decision_margin.',
            })
        if attrs['state_confidence']['samples'] != raw_total:
            raise serializers.ValidationError({
                'state_confidence': 'Samples must equal raw-state observations.',
            })
        if attention_total != raw_total:
            raise serializers.ValidationError({
                'attention_counts': 'Must equal raw-state observations.',
            })
        if attrs['attention_confidence']['samples'] != ready_total:
            raise serializers.ValidationError({
                'attention_confidence': 'Samples must equal ready attention outputs.',
            })
        return attrs


class EngagementIngestionSerializer(serializers.Serializer):
    schema_version = serializers.IntegerField(min_value=1, max_value=2)
    ingestion_id = serializers.UUIDField()
    pipeline_version = serializers.CharField(max_length=50)
    session_id = serializers.IntegerField(min_value=1)
    slide_event_id = serializers.IntegerField(min_value=1)
    camera_id = serializers.IntegerField(min_value=1, required=False)
    captured_at = serializers.DateTimeField()
    counts = EngagementCountsSerializer()
    total_detected = serializers.IntegerField(min_value=1)
    unclassified_count = serializers.IntegerField(min_value=0)
    average_confidence = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100,
    )
    diagnostics = StageDiagnosticsSerializer(required=False)

    def validate(self, attrs):
        if attrs['schema_version'] == 2 and not attrs.get('camera_id'):
            raise serializers.ValidationError({
                'camera_id': 'Schema version 2 requires a camera ID.',
            })
        classified = sum(attrs['counts'][category] for category in CATEGORIES)
        if classified + attrs['unclassified_count'] != attrs['total_detected']:
            raise serializers.ValidationError({
                'total_detected': 'Must equal classified counts plus unclassified_count.',
            })
        return attrs


def _ingest_response(serializer):
    try:
        summary, alert, created = ingest_engagement(serializer.validated_data)
    except (ClassroomSession.DoesNotExist, SlideEvent.DoesNotExist):
        raise serializers.ValidationError({'detail': 'Session or slide event was not found.'})
    except ValueError as error:
        raise serializers.ValidationError({'detail': str(error)})
    return Response(
        summary_payload(summary, alert),
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


WORKER_STATE_TRANSITIONS = {
    CameraWorkerStatus.State.STARTING: {
        CameraWorkerStatus.State.STARTING,
        CameraWorkerStatus.State.ONLINE,
        CameraWorkerStatus.State.RECONNECTING,
        CameraWorkerStatus.State.OFFLINE,
        CameraWorkerStatus.State.STOPPED,
    },
    CameraWorkerStatus.State.ONLINE: {
        CameraWorkerStatus.State.ONLINE,
        CameraWorkerStatus.State.RECONNECTING,
        CameraWorkerStatus.State.OFFLINE,
        CameraWorkerStatus.State.STOPPED,
    },
    CameraWorkerStatus.State.RECONNECTING: {
        CameraWorkerStatus.State.RECONNECTING,
        CameraWorkerStatus.State.ONLINE,
        CameraWorkerStatus.State.OFFLINE,
        CameraWorkerStatus.State.STOPPED,
    },
    CameraWorkerStatus.State.OFFLINE: {
        CameraWorkerStatus.State.OFFLINE,
        CameraWorkerStatus.State.STARTING,
        CameraWorkerStatus.State.RECONNECTING,
        CameraWorkerStatus.State.STOPPED,
    },
    CameraWorkerStatus.State.STOPPED: {
        CameraWorkerStatus.State.STOPPED,
        CameraWorkerStatus.State.STARTING,
    },
}


class CameraWorkerHeartbeatSerializer(serializers.Serializer):
    session_id = serializers.IntegerField(min_value=1)
    camera_id = serializers.IntegerField(min_value=1)
    state = serializers.ChoiceField(choices=CameraWorkerStatus.State.choices)
    source_type = serializers.ChoiceField(choices=CameraWorkerStatus.SourceType.choices)
    reason = serializers.ChoiceField(
        choices=CameraWorkerStatus.Reason.choices,
        required=False,
        allow_blank=True,
        default='',
    )
    pipeline_version = serializers.CharField(max_length=50)
    analysis_rate = serializers.DecimalField(
        max_digits=6, decimal_places=2, min_value=0, default=0,
    )
    yolo_candidates = serializers.IntegerField(min_value=0, default=0)
    valid_faces = serializers.IntegerField(min_value=0, default=0)
    confirmed_students = serializers.IntegerField(min_value=0, default=0)
    unclassified_students = serializers.IntegerField(min_value=0, default=0)
    counts = EngagementCountsSerializer(required=False, default=lambda: {
        category: 0 for category in CATEGORIES
    })

    def validate(self, attrs):
        classified = sum(attrs['counts'][category] for category in CATEGORIES)
        if classified + attrs['unclassified_students'] != attrs['confirmed_students']:
            raise serializers.ValidationError({
                'confirmed_students': (
                    'Must equal classified counts plus unclassified_students.'
                ),
            })
        if attrs['valid_faces'] > attrs['yolo_candidates']:
            raise serializers.ValidationError({
                'valid_faces': 'Cannot exceed yolo_candidates.',
            })
        return attrs


def _camera_runtime_payload(link, record, *, now=None):
    now = now or timezone.now()
    timeout = max(1, settings.PIPELINE_HEARTBEAT_TIMEOUT_SECONDS)
    stale = bool(
        record
        and record.state != CameraWorkerStatus.State.STOPPED
        and record.last_heartbeat < now - timedelta(seconds=timeout)
    )
    state_value = CameraWorkerStatus.State.OFFLINE if stale else (
        record.state if record else CameraWorkerStatus.State.STOPPED
    )
    reason = CameraWorkerStatus.Reason.HEARTBEAT_STALE if stale else (
        record.reason if record else ''
    )
    counts = record.latest_counts if record else {category: 0 for category in CATEGORIES}
    return {
        'camera_id': link.camera_id,
        'name': link.camera.camera_name,
        'ip_address': link.camera.ip_address,
        'position': link.camera.position,
        'position_label': link.camera.get_position_display(),
        'official_analytics': True,
        'state': state_value,
        'state_label': CameraWorkerStatus.State(state_value).label,
        'source_type': record.source_type if record else None,
        'source_label': record.get_source_type_display() if record else None,
        'reason': reason,
        'last_heartbeat': record.last_heartbeat.isoformat() if record else None,
        'pipeline_version': record.pipeline_version if record else None,
        'analysis_rate': float(record.analysis_rate) if record else 0,
        'yolo_candidates': record.yolo_candidates if record else 0,
        'valid_faces': record.valid_faces if record else 0,
        'confirmed_students': record.confirmed_students if record else 0,
        'unclassified_students': record.unclassified_students if record else 0,
        'counts': counts,
    }


def _station_forbidden():
    return Response(
        {'detail': 'This station is not authorized for the requested classroom or session.'},
        status=status.HTTP_403_FORBIDDEN,
    )


class EngagementIngestionView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        station, _, auth_error = authenticate_pipeline_request(request)
        if auth_error:
            return auth_error
        serializer = EngagementIngestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if station is not None:
            session = ClassroomSession.objects.select_related('subject__classroom').filter(
                pk=serializer.validated_data['session_id'],
            ).first()
            if session is None or not station_allows_session(station, session):
                return _station_forbidden()
            touch_station(station)
        return _ingest_response(serializer)


class PipelineSessionContextView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, pk):
        station, _, auth_error = authenticate_pipeline_request(request)
        if auth_error:
            return auth_error

        session = get_object_or_404(
            ClassroomSession.objects.select_related('subject__classroom')
            .prefetch_related('session_cameras__camera'),
            pk=pk,
        )
        if station is not None:
            if not station_allows_session(station, session):
                return _station_forbidden()
            touch_station(station)
        event = session.slide_events.order_by('-entered_at', '-pk').first()
        return Response({
            'session_id': session.pk,
            'active': session.started_at is not None and session.ended_at is None,
            'preparing': session.started_at is None and session.ended_at is None,
            'slide_event_id': event.pk if event else None,
            'slide_id': event.slide_id if event else None,
            'cameras': [
                {
                    'id': link.camera_id,
                    'name': link.camera.camera_name,
                    'position': link.camera.position,
                }
                for link in session.session_cameras.all()
            ],
        })


def _pipeline_session_queryset():
    return ClassroomSession.objects.select_related(
        'subject__classroom',
    ).prefetch_related(
        Prefetch(
            'session_cameras',
            queryset=SessionCamera.objects.select_related('camera').order_by(
                'camera__position', 'camera_id',
            ),
            to_attr='_pipeline_camera_links',
        ),
        Prefetch(
            'camera_worker_statuses',
            queryset=CameraWorkerStatus.objects.order_by('camera_id'),
            to_attr='_pipeline_worker_statuses',
        ),
        Prefetch(
            'slide_events',
            queryset=SlideEvent.objects.order_by('-entered_at', '-pk'),
            to_attr='_pipeline_slide_events',
        ),
    )


def _session_camera_health(session):
    records = {
        record.camera_id: record
        for record in getattr(session, '_pipeline_worker_statuses', [])
    }
    return [
        _camera_runtime_payload(link, records.get(link.camera_id))
        for link in getattr(session, '_pipeline_camera_links', [])
    ]


PREVIEW_LEASE_SECONDS = 6
PREVIEW_FRAME_SECONDS = 3


def _preview_key(session_id, camera_id):
    return f'camera-preview:{session_id}:{camera_id}'


class PreviewBoxSerializer(serializers.Serializer):
    left = serializers.IntegerField(min_value=0, max_value=999)
    top = serializers.IntegerField(min_value=0, max_value=999)
    right = serializers.IntegerField(min_value=1, max_value=1000)
    bottom = serializers.IntegerField(min_value=1, max_value=1000)
    state = serializers.ChoiceField(choices=('detecting', 'confirmed', 'unclassified'))
    track_id = serializers.IntegerField(min_value=1, required=False)
    result = serializers.ChoiceField(choices=tuple(name.title() for name in CATEGORIES), required=False, allow_null=True)
    raw_state = serializers.ChoiceField(choices=('Bored', 'Confused', 'Drowsy', 'Engaged', 'LookingAway'), required=False)
    state_score = serializers.FloatField(min_value=0, max_value=1, required=False)
    attention = serializers.ChoiceField(choices=('HigherAttention', 'LowerAttention'), required=False, allow_null=True)
    attention_margin = serializers.FloatField(min_value=0, required=False, allow_null=True)
    features = serializers.DictField(child=serializers.FloatField(), required=False)
    attention_features = serializers.DictField(child=serializers.FloatField(), required=False, allow_null=True)

    def validate_features(self, values):
        if len(values) > 25 or any(
            (name not in self.geometry_names and not name.startswith('bs_')) or len(name) > 32 or not isfinite(value)
            for name, value in values.items()
        ):
            raise serializers.ValidationError('Invalid facial features.')
        return values

    def validate_attention_features(self, values):
        names = set(self.geometry_names) | {name.replace('mean_', 'std_') for name in self.geometry_names}
        if values is not None and (values.keys() != names or not all(map(isfinite, values.values()))):
            raise serializers.ValidationError('Invalid temporal attention features.')
        return values

    geometry_names = ('mean_pitch', 'mean_yaw', 'mean_roll', 'mean_Gh', 'mean_Gv')

    def validate(self, attrs):
        if attrs['right'] <= attrs['left'] or attrs['bottom'] <= attrs['top']:
            raise serializers.ValidationError('Invalid detection box.')
        for name in ('state_score', 'attention_margin'):
            value = attrs.get(name)
            if value is not None and not isfinite(value):
                raise serializers.ValidationError({name: 'Score must be finite.'})
        return attrs


class PreviewFrameSerializer(serializers.Serializer):
    lease = serializers.UUIDField()
    jpeg = serializers.CharField(max_length=124_000, trim_whitespace=False)
    boxes = PreviewBoxSerializer(many=True, max_length=128)

    def validate_jpeg(self, value):
        try:
            jpeg = base64.b64decode(value, validate=True)
        except (ValueError, binascii.Error):
            raise serializers.ValidationError('Invalid preview JPEG.')
        if not jpeg.startswith(b'\xff\xd8\xff') or not jpeg.endswith(b'\xff\xd9'):
            raise serializers.ValidationError('Invalid preview JPEG.')
        return value


class SessionCameraPreviewView(APIView):
    permission_classes = [IsOrganizationUser]
    http_method_names = ['get', 'options']

    def get(self, request, pk, camera_pk):
        expire_prepared_sessions(user=request.user)
        link = get_object_or_404(
            SessionCamera.objects.select_related('camera'),
            session_id=pk, camera_id=camera_pk,
            session__user=request.user, session__ended_at__isnull=True,
            session__archived_at__isnull=True,
            session_id__in=sessions_for_user(request.user).values('pk'),
        )
        record = CameraWorkerStatus.objects.filter(session_id=pk, camera_id=camera_pk).first()
        key = _preview_key(pk, camera_pk)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        if record and record.source_type == CameraWorkerStatus.SourceType.LIVE:
            # The short lease also stops publishing after abrupt tab or network closure.
            if not cache.touch(key, PREVIEW_LEASE_SECONDS):
                cache.add(key, str(uuid4()), PREVIEW_LEASE_SECONDS)
            lease = cache.get(key)
            if _camera_runtime_payload(link, record)['state'] == CameraWorkerStatus.State.ONLINE:
                frame = cache.get(f'{key}:{lease}')
                if frame:
                    response = Response(frame)
        response['Cache-Control'] = 'private, no-store'
        return response


class PipelineCameraPreviewView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ['post', 'options']

    def post(self, request, pk, camera_pk):
        station, _, auth_error = authenticate_pipeline_request(request)
        if auth_error:
            return auth_error
        if station is not None:
            session = ClassroomSession.objects.select_related('subject__classroom').filter(pk=pk).first()
            if session is None or not station_allows_session(station, session):
                return _station_forbidden()
        key = _preview_key(pk, camera_pk)
        lease = cache.get(key)
        if not lease:
            return Response(status=status.HTTP_204_NO_CONTENT)
        serializer = PreviewFrameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        frame = dict(serializer.validated_data)
        if str(frame.pop('lease')) != lease:
            return Response(status=status.HTTP_204_NO_CONTENT)
        if SessionCamera.objects.filter(
            session_id=pk, camera_id=camera_pk,
            session__ended_at__isnull=True, session__archived_at__isnull=True,
        ).exists() and CameraWorkerStatus.objects.filter(
            session_id=pk, camera_id=camera_pk,
            source_type=CameraWorkerStatus.SourceType.LIVE,
            state=CameraWorkerStatus.State.ONLINE,
        ).exists():
            cache.set(f'{key}:{lease}', frame, PREVIEW_FRAME_SECONDS)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PipelineWorkDiscoveryView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        auth_station, _, auth_error = authenticate_pipeline_request(request)
        if auth_error:
            return auth_error
        expire_prepared_sessions()
        sessions = _pipeline_session_queryset().filter(
            ended_at__isnull=True,
            archived_at__isnull=True,
            session_cameras__isnull=False,
        ).distinct().order_by('pk')
        station = None
        if auth_station is not None:
            touch_station(auth_station)
            allowed_classrooms = station_classroom_ids(auth_station)
            sessions = sessions.filter(
                subject__classroom__organization_id=auth_station.organization_id,
                subject__classroom_id__in=allowed_classrooms,
            )
            if request.query_params.get('station') == '1' and auth_station.scheduled_enabled:
                station = auth_station
                sessions = sessions.filter(scheduled_station=station)
            else:
                sessions = sessions.filter(scheduled_station__isnull=True)
        else:
            station = (
                ScheduleStation.objects.filter(is_active=True, scheduled_enabled=True).order_by('pk').first()
                if request.query_params.get('station') == '1' and settings.SCHEDULED_STATION_ENABLED
                else None
            )
            if station:
                sessions = sessions.filter(
                    scheduled_station=station,
                    subject__classroom__organization_id=station.organization_id,
                )
            else:
                sessions = sessions.filter(scheduled_station__isnull=True)
        payload = {
            'sessions': [
                {
                    'session_id': session.pk,
                    'classroom_id': session.subject.classroom_id,
                    'active': session.started_at is not None,
                    'started_at': session.started_at,
                    'slide_event_id': (
                        session._pipeline_slide_events[0].pk
                        if session._pipeline_slide_events else None
                    ),
                    'slide_id': (
                        session._pipeline_slide_events[0].slide_id
                        if session._pipeline_slide_events else None
                    ),
                    'cameras': [
                        {
                            **camera,
                            'preview_lease': cache.get(_preview_key(session.pk, camera['camera_id'])),
                        }
                        for camera in _session_camera_health(session)
                    ],
                    **({'scheduled': True} if station else {}),
                }
                for session in sessions
            ],
        }
        if station:
            payload['station_generation'] = station.generation
        if auth_station is not None:
            payload['probe_cameras'] = probe_cameras_for_station(auth_station)
        return Response(payload)


class PipelineCameraAvailabilityItemSerializer(serializers.Serializer):
    camera_id = serializers.IntegerField(min_value=1)
    state = serializers.ChoiceField(choices=CameraAvailability.State.choices)


class PipelineCameraAvailabilitySerializer(serializers.Serializer):
    cameras = PipelineCameraAvailabilityItemSerializer(many=True, allow_empty=False, max_length=50)

    def validate_cameras(self, value):
        ids = [item['camera_id'] for item in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError('Camera IDs must be unique.')
        return value


class PipelineCameraAvailabilityView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ['post', 'options']

    def post(self, request):
        auth_station, _, auth_error = authenticate_pipeline_request(request)
        if auth_error:
            return auth_error
        serializer = PipelineCameraAvailabilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        station = auth_station
        if station is None:
            station = ScheduleStation.objects.filter(is_active=True).order_by('pk').first()
            if station is None:
                return Response(status=status.HTTP_204_NO_CONTENT)
        items = serializer.validated_data['cameras']
        camera_ids = [item['camera_id'] for item in items]
        cameras = {
            camera.pk: camera
            for camera in Camera.objects.select_related('classroom').filter(
                pk__in=camera_ids,
                archived_at__isnull=True,
                status=Camera.Status.ACTIVE,
            )
        }
        if len(cameras) != len(camera_ids) or any(
            not station_allows_camera(station, camera) for camera in cameras.values()
        ):
            return _station_forbidden()
        now = timezone.now()
        with transaction.atomic():
            for item in items:
                CameraAvailability.objects.update_or_create(
                    station=station,
                    camera=cameras[item['camera_id']],
                    defaults={'state': item['state'], 'checked_at': now},
                )
            touch_station(station, now)
        return Response(status=status.HTTP_204_NO_CONTENT)


class StationSignalSerializer(serializers.Serializer):
    component = serializers.ChoiceField(choices=ScheduleStationSignal.Component.choices)
    generation = serializers.IntegerField(min_value=0)
    idle = serializers.BooleanField()


class ScheduleStationSignalView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        auth_station, _, auth_error = authenticate_pipeline_request(request)
        if auth_error:
            return auth_error
        serializer = StationSignalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        station = auth_station
        if station is None:
            if not settings.SCHEDULED_STATION_ENABLED:
                return Response(status=status.HTTP_204_NO_CONTENT)
            station = ScheduleStation.objects.filter(
                is_active=True, scheduled_enabled=True,
            ).order_by('pk').first()
        if not station:
            return Response(status=status.HTTP_204_NO_CONTENT)
        lock_organization(station.organization_id)
        station.refresh_from_db(fields=['generation'])
        now = timezone.now()
        touch_station(station, now)
        data = serializer.validated_data
        if data['generation'] == station.generation:
            ScheduleStationSignal.objects.update_or_create(
                station=station,
                component=data['component'],
                defaults={
                    'generation': data['generation'],
                    'idle': data['idle'],
                    'seen_at': now,
                },
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class CameraWorkerHeartbeatView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        auth_station, _, auth_error = authenticate_pipeline_request(request)
        if auth_error:
            return auth_error
        serializer = CameraWorkerHeartbeatSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with transaction.atomic():
            session = get_object_or_404(
                ClassroomSession.objects.select_related('subject__classroom').select_for_update(of=('self',)),
                pk=data['session_id'],
            )
            if auth_station is not None:
                if not station_allows_session(auth_station, session):
                    return _station_forbidden()
                touch_station(auth_station)
            link = get_object_or_404(
                SessionCamera.objects.select_related('camera'),
                session=session,
                camera_id=data['camera_id'],
            )
            if session.ended_at and data['state'] != CameraWorkerStatus.State.STOPPED:
                raise serializers.ValidationError({
                    'state': 'An ended session accepts only the Stopped state.',
                })

            record = CameraWorkerStatus.objects.select_for_update().filter(
                session=session,
                camera_id=link.camera_id,
            ).first()
            if record is None and data['state'] not in {
                CameraWorkerStatus.State.STARTING,
                CameraWorkerStatus.State.STOPPED,
            }:
                raise serializers.ValidationError({
                    'state': 'A camera worker must begin in Starting state.',
                })
            if record and data['state'] not in WORKER_STATE_TRANSITIONS[record.state]:
                raise serializers.ValidationError({
                    'state': f'Cannot transition from {record.state} to {data["state"]}.',
                })

            defaults = {
                'state': data['state'],
                'source_type': data['source_type'],
                'reason': data['reason'],
                'pipeline_version': data['pipeline_version'],
                'analysis_rate': data['analysis_rate'],
                'yolo_candidates': data['yolo_candidates'],
                'valid_faces': data['valid_faces'],
                'confirmed_students': data['confirmed_students'],
                'unclassified_students': data['unclassified_students'],
                'latest_counts': data['counts'],
                'last_heartbeat': timezone.now(),
            }
            record, created = CameraWorkerStatus.objects.update_or_create(
                session=session,
                camera_id=link.camera_id,
                defaults=defaults,
            )

        if record.state != CameraWorkerStatus.State.ONLINE:
            key = _preview_key(session.pk, link.camera_id)
            lease = cache.get(key)
            if lease:
                cache.delete_many((key, f'{key}:{lease}'))
        return Response(
            _camera_runtime_payload(link, record),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class SessionCameraHealthView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request, pk):
        expire_prepared_sessions(user=request.user)
        session = get_object_or_404(
            _pipeline_session_queryset().filter(
                pk__in=sessions_for_user(request.user).values('pk'),
            ),
            pk=pk,
        )
        return Response({
            'session_id': session.pk,
            'active': session.started_at is not None and session.ended_at is None,
            'preparing': session.started_at is None and session.ended_at is None,
            'cameras': _session_camera_health(session),
        })


class EngagementSimulatorView(APIView):
    permission_classes = [IsOrganizationUser]

    def post(self, request, pk):
        if not settings.DEBUG or not settings.ENABLE_PIPELINE_SIMULATOR:
            return Response({'detail': 'The engagement simulator is disabled.'}, status=status.HTTP_404_NOT_FOUND)
        session = get_object_or_404(
            sessions_for_user(request.user).filter(
                user=request.user,
                started_at__isnull=False,
                ended_at__isnull=True,
            ),
            pk=pk,
        )
        if session.session_cameras.exists():
            raise serializers.ValidationError({
                'detail': (
                    'The simulator is available only for sessions without assigned cameras.'
                ),
            })
        event = session.slide_events.order_by('-entered_at', '-pk').first()
        if event is None:
            raise serializers.ValidationError({'detail': 'Enter a presentation slide first.'})

        sequence = event.summaries.filter(
            pipeline_version=SIMULATOR_PIPELINE_VERSION,
        ).count() % 8
        if sequence in (4, 5, 6):
            counts = {'engaged': 3, 'attentive': 3, 'confused': 2, 'bored': 3, 'disengaged': 19}
        else:
            engaged = random.randint(14, 19)
            counts = {
                'engaged': engaged,
                'attentive': 22 - engaged,
                'confused': 3,
                'bored': 2,
                'disengaged': 3,
            }
        payload = {
            'schema_version': 1,
            'ingestion_id': uuid4(),
            'pipeline_version': SIMULATOR_PIPELINE_VERSION,
            'session_id': session.pk,
            'slide_event_id': event.pk,
            'captured_at': timezone.now(),
            'counts': counts,
            'total_detected': 32,
            'unclassified_count': 2,
            'average_confidence': '86.00',
        }
        serializer = EngagementIngestionSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        return _ingest_response(serializer)
