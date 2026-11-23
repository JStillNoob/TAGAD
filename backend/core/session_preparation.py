from django.db.models import Q
from django.utils import timezone
from django.http import Http404

from .models import ClassroomSession
from .session_lifecycle import cancel_preparation, locked_meeting
from .scheduled_sessions import PREPARATION_TIMEOUT, preparation_deadline


def expire_prepared_sessions(*, user=None, organization_id=None):
    now = timezone.now()
    sessions = ClassroomSession.objects.filter(
        started_at__isnull=True,
        ended_at__isnull=True,
    ).filter(
        Q(prepared_at__lte=now - PREPARATION_TIMEOUT) | Q(scheduled_ends_at__lte=now),
    )
    if user is not None:
        sessions = sessions.filter(user=user)
    if organization_id is not None:
        sessions = sessions.filter(subject__classroom__organization_id=organization_id)
    deleted = 0
    for session_id in sessions.values_list('pk', flat=True):
        try:
            with locked_meeting(session_id) as session:
                if session.started_at is None and session.ended_at is None and preparation_deadline(session) <= now:
                    deleted += cancel_preparation(session)
        except Http404:
            continue
    return deleted
