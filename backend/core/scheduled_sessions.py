from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import F
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException

from .edge_stations import station_covers_classroom
from .models import AcademicTerm, ClassroomSession, Organization, ScheduledOccurrence, ScheduleStation, ScheduleStationSignal, User


PREPARATION_WINDOW = timedelta(minutes=10)
PREPARATION_TIMEOUT = timedelta(minutes=30)


class ScheduleBlocked(APIException):
    status_code = 409

    def __init__(self, code, detail):
        self.detail = {'code': code, 'detail': detail}


def lock_organization(organization_id):
    if organization_id:
        Organization.objects.select_for_update().get(pk=organization_id)


def station_for(user, classroom_id=None):
    stations = ScheduleStation.objects.filter(
        organization_id=user.organization_id,
        is_active=True,
        scheduled_enabled=True,
    )
    if classroom_id is not None:
        assigned = stations.filter(classrooms__pk=classroom_id).order_by('pk').first()
        if assigned is not None:
            return assigned
        return stations.filter(classrooms__isnull=True).order_by('pk').first()
    return stations.order_by('pk').first()


def term_boundary_issue(term, now, *, starting=False):
    if not term:
        return None
    if term.status == AcademicTerm.Status.CLOSED:
        return 'term_closed', 'This academic term is closed.'
    day = now.astimezone(ZoneInfo(term.timezone)).date()
    if day > term.end_date:
        return 'term_ended', 'This academic term has ended. Ask your organization admin about the next term.'
    if starting and day < term.start_date:
        return 'term_not_started', 'This academic term has not started yet.'
    return None


def station_health(station, now, *, require_idle):
    components = {ScheduleStationSignal.Component.CONTROLLER}
    if settings.TAGAD_RECORD_SESSIONS:
        components.add(ScheduleStationSignal.Component.RECORDER)
    cutoff = now - timedelta(seconds=max(15, settings.PIPELINE_HEARTBEAT_TIMEOUT_SECONDS))
    signals = {signal.component: signal for signal in station.signals.filter(component__in=components, seen_at__gte=cutoff)}
    if components - signals.keys():
        return 'station_unavailable', 'Processing station unavailable. Check that TAGAD is running on the camera laptop, then retry.'
    if require_idle and any(not signal.idle or signal.generation != station.generation for signal in signals.values()):
        return 'station_finishing', 'Finishing the previous session. Wait for the station to release the cameras.'
    if not require_idle and any(signal.generation != station.generation for signal in signals.values()):
        return 'station_initializing', 'The processing station is still preparing this class.'
    return None


def preparation_blocker(station, occurrence, now):
    if blocker := term_boundary_issue(occurrence.subject.academic_term, now):
        return blocker
    if now < occurrence.starts_at - PREPARATION_WINDOW:
        return 'too_early', 'Camera preparation opens 10 minutes before class.'
    if now >= occurrence.ends_at:
        return 'slot_ended', 'This class time has ended. Ask your organization admin about a makeup class.'
    meeting = ClassroomSession.objects.filter(scheduled_station=station, ended_at__isnull=True).first()
    if meeting:
        if meeting.reserved_room_id == occurrence.subject.classroom_id:
            return 'room_in_use', 'Room still in use. You can review slides while the previous class ends.'
        return 'station_busy', 'The processing station is in use by another class.'
    return station_health(station, now, require_idle=True)


def reservation_fields(user, subject, cameras, occurrence_id, *, prepared):
    org_station = station_for(user)
    if not org_station and occurrence_id is None:
        return {}
    if not org_station:
        raise ScheduleBlocked('pilot_inactive', 'Scheduled starts are not enabled for this organization yet.')
    if occurrence_id is None or not prepared:
        raise ScheduleBlocked('schedule_required', 'Choose a class in Today’s Classes and use Prepare Session.')
    station = station_for(user, classroom_id=subject.classroom_id)
    if not station:
        raise ScheduleBlocked('station_unavailable', 'No active processing station is assigned to this classroom.')
    occurrence = ScheduledOccurrence.objects.filter(
        pk=occurrence_id, subject_id=subject.pk, subject__teacher=user,
        subject__academic_term__organization_id=user.organization_id,
        subject__academic_term__status=AcademicTerm.Status.ACTIVE, cancelled=False,
    ).select_related('subject__classroom').first()
    if user.role != User.Role.TEACHER or not occurrence:
        raise serializers.ValidationError({'occurrence': 'Choose a published class assigned to you.'})
    if not cameras or any(not camera.ip_address for camera in cameras):
        raise serializers.ValidationError({'cameras': 'Choose at least one camera with a configured IP address in this classroom.'})
    now = timezone.now()
    blocker = preparation_blocker(station, occurrence, now)
    if blocker:
        raise ScheduleBlocked(*blocker)
    station.generation += 1
    station.save(update_fields=['generation'])
    return {
        'occurrence_id': occurrence.pk, 'reserved_room_id': subject.classroom_id, 'scheduled_station_id': station.pk,
        'scheduled_starts_at': occurrence.starts_at, 'scheduled_ends_at': occurrence.ends_at,
    }


def validate_scheduled_start(session):
    now = timezone.now()
    if blocker := term_boundary_issue(session.subject.academic_term, now, starting=True):
        raise ScheduleBlocked(*blocker)
    org_station = station_for(session.user)
    if not session.occurrence_id:
        if org_station:
            raise ScheduleBlocked('schedule_required', 'Cancel this preparation, then choose a class in Today’s Classes.')
        return
    station = ScheduleStation.objects.filter(
        pk=session.scheduled_station_id,
        organization_id=session.user.organization_id,
        is_active=True,
        scheduled_enabled=True,
    ).first()
    slot = session.occurrence
    if (
        not station or not station_covers_classroom(station, session.reserved_room_id)
        or slot.subject_id != session.subject_id or slot.cancelled
        or session.subject.teacher_id != session.user_id or session.user.role != User.Role.TEACHER
        or session.subject.classroom_id != session.reserved_room_id
        or session.subject.academic_term.organization_id != station.organization_id
        or session.subject.academic_term.status != AcademicTerm.Status.ACTIVE
        or (slot.starts_at, slot.ends_at) != (session.scheduled_starts_at, session.scheduled_ends_at)
    ):
        raise ScheduleBlocked('schedule_changed', 'This class is no longer available. Cancel preparation and check Today’s Classes.')
    if not session.scheduled_starts_at <= now < session.scheduled_ends_at:
        raise ScheduleBlocked('outside_slot', 'Start is available only during the scheduled class time.')
    if blocker := station_health(station, now, require_idle=False):
        raise ScheduleBlocked(*blocker)


def preparation_deadline(session):
    deadline = session.prepared_at + PREPARATION_TIMEOUT
    if session.scheduled_ends_at:
        deadline = min(deadline, session.scheduled_ends_at)
    return deadline


def release_schedule(session):
    if session.scheduled_station_id:
        ScheduleStation.objects.filter(pk=session.scheduled_station_id).update(generation=F('generation') + 1)
