from datetime import timedelta
import hashlib
import hmac
import secrets

from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from .models import Camera, Classroom, Organization, ScheduleStation


STATION_KEY_PREFIX = 'tgd_'


def hash_station_key(raw_key):
    return hashlib.sha256(raw_key.encode('utf-8')).hexdigest()


def generate_station_key():
    raw_key = f'{STATION_KEY_PREFIX}{secrets.token_urlsafe(32)}'
    return raw_key, raw_key[:12], hash_station_key(raw_key)


def station_classroom_ids(station):
    assigned = list(
        station.classrooms.filter(
            organization_id=station.organization_id,
            archived_at__isnull=True,
        ).values_list('pk', flat=True),
    )
    if assigned:
        return set(assigned)
    return set(
        Classroom.objects.filter(
            organization_id=station.organization_id,
            archived_at__isnull=True,
        ).values_list('pk', flat=True),
    )


def station_covers_classroom(station, classroom_id):
    if station.classrooms.exists():
        return station.classrooms.filter(
            pk=classroom_id,
            organization_id=station.organization_id,
            archived_at__isnull=True,
        ).exists()
    return Classroom.objects.filter(
        pk=classroom_id,
        organization_id=station.organization_id,
        archived_at__isnull=True,
    ).exists()


def station_allows_session(station, session):
    if session.subject.classroom.organization_id != station.organization_id:
        return False
    if session.scheduled_station_id and session.scheduled_station_id != station.pk:
        return False
    return station_covers_classroom(station, session.subject.classroom_id)


def station_allows_camera(station, camera):
    if camera.classroom.organization_id != station.organization_id:
        return False
    return station_covers_classroom(station, camera.classroom_id)


def station_is_online(station, now=None):
    if not station.is_active or not station.last_seen_at:
        return False
    now = now or timezone.now()
    timeout = max(15, settings.EDGE_AVAILABILITY_TIMEOUT_SECONDS)
    return station.last_seen_at >= now - timedelta(seconds=timeout)


def touch_station(station, now=None):
    now = now or timezone.now()
    ScheduleStation.objects.filter(pk=station.pk).update(last_seen_at=now)
    station.last_seen_at = now


def probe_cameras_for_station(station):
    classroom_ids = station_classroom_ids(station)
    if not classroom_ids:
        return []
    cameras = Camera.objects.filter(
        classroom_id__in=classroom_ids,
        archived_at__isnull=True,
        status=Camera.Status.ACTIVE,
        ip_address__isnull=False,
    ).order_by('classroom_id', 'position', 'pk')
    return [
        {
            'camera_id': camera.pk,
            'classroom_id': camera.classroom_id,
            'position': camera.position,
            'ip_address': camera.ip_address,
        }
        for camera in cameras
    ]


def authenticate_pipeline_request(request):
    supplied = request.headers.get('X-Pipeline-Key', '').strip()
    if supplied:
        digest = hash_station_key(supplied)
        station = (
            ScheduleStation.objects.select_related('organization')
            .filter(
                key_hash=digest,
                is_active=True,
                organization__status=Organization.Status.ACTIVE,
                organization__archived_at__isnull=True,
            )
            .first()
        )
        if station is not None:
            return station, False, None

    expected = settings.PIPELINE_API_KEY
    if expected and supplied and hmac.compare_digest(supplied, expected):
        return None, True, None

    has_any_station_key = ScheduleStation.objects.filter(
        is_active=True,
    ).exclude(key_hash='').exists()
    if not expected and not has_any_station_key:
        return None, False, Response(
            {'detail': 'Pipeline ingestion is not configured.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return None, False, Response(
        {'detail': 'Invalid pipeline credential.'},
        status=status.HTTP_403_FORBIDDEN,
    )
