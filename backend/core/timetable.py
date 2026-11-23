from collections import defaultdict
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework import serializers

from .models import AcademicTerm, ScheduledOccurrence, User


def utc_time(day, local_time, zone):
    wall_time = datetime.combine(day, local_time)
    choices = {
        instant for fold in (0, 1)
        if (instant := wall_time.replace(tzinfo=zone, fold=fold).astimezone(UTC))
        .astimezone(zone).replace(tzinfo=None) == wall_time
    }
    if len(choices) != 1:
        raise serializers.ValidationError({'detail': f'Choose an unambiguous local time on {day}.'})
    return choices.pop()


def check_subject(subject):
    classroom, teacher = subject.classroom, subject.teacher
    if (
        subject.is_archived or classroom.is_archived or teacher.role != User.Role.TEACHER
        or not teacher.is_active or teacher.status != User.Status.ACTIVE
        or classroom.organization_id != subject.academic_term.organization_id
        or teacher.organization_id != classroom.organization_id
    ):
        raise serializers.ValidationError({'detail': f'{subject.subject_code} · {subject.section} needs an active room and teacher in this organization.'})


def occurrence(subject, day, start, end, *, schedule=None):
    term = subject.academic_term
    zone = ZoneInfo(term.timezone)
    return ScheduledOccurrence(
        subject=subject, schedule=schedule, local_date=day,
        starts_at=utc_time(day, start, zone), ends_at=utc_time(day, end, zone),
    )


def validate_conflicts(new_dates, existing_dates):
    grouped = defaultdict(list)
    for row, is_new in [(r, False) for r in existing_dates] + [(r, True) for r in new_dates]:
        subject = row.subject
        for key in (
            ('Room', subject.classroom_id), ('Teacher', subject.teacher_id),
            ('Section', (subject.academic_term_id, subject.section.strip().casefold())),
        ):
            grouped[key].append((row, is_new))

    for (resource, _), entries in grouped.items():
        last = last_new = None
        for row, is_new in sorted(entries, key=lambda item: item[0].starts_at):
            conflict = last if is_new else last_new
            if conflict and conflict.ends_at > row.starts_at:
                draft, booked = (row, conflict) if is_new else (conflict, row)
                zone = ZoneInfo(draft.subject.academic_term.timezone)
                start, end = booked.starts_at.astimezone(zone), booked.ends_at.astimezone(zone)
                name = f'{booked.subject.subject_code} · {booked.subject.section}'
                resource_name = {
                    'Room': f'Room {draft.subject.classroom.room_code}',
                    'Teacher': draft.subject.teacher.get_full_name() or draft.subject.teacher.username,
                    'Section': draft.subject.section,
                }[resource]
                raise serializers.ValidationError({
                    'detail': f'{resource_name} is booked for {name} on {start:%a, %b %d, %Y}, {start:%H:%M}–{end:%H:%M}. Choose another time.',
                    'schedule_id': draft.schedule_id,
                })
            if last is None or row.ends_at > last.ends_at:
                last = row
            if is_new and (last_new is None or row.ends_at > last_new.ends_at):
                last_new = row


def reserved_dates(organization_id):
    return ScheduledOccurrence.objects.filter(
        subject__academic_term__organization_id=organization_id,
        subject__academic_term__status=AcademicTerm.Status.ACTIVE,
        cancelled=False,
    ).select_related('subject__academic_term', 'subject__classroom', 'subject__teacher')


def publish(term, slots):
    if (term.end_date - term.start_date).days > 731:
        raise serializers.ValidationError({'detail': 'A publishable term can span at most two years.'})
    now = timezone.now()
    changed = [slot for slot in slots if slot.dirty]
    existing = {
        (row.schedule_id, row.local_date): row for row in ScheduledOccurrence.objects.filter(
            schedule_id__in=[slot.pk for slot in changed],
        )
    }
    planned = {}
    for slot in changed:
        if slot.removed:
            continue
        check_subject(slot.subject)
        if not term.start_date <= slot.effective_start <= slot.effective_end <= term.end_date:
            raise serializers.ValidationError({'detail': 'Adjust the weekly slot dates to fit inside the term.', 'schedule_id': slot.pk})
        day = max(slot.effective_start, now.astimezone(ZoneInfo(term.timezone)).date())
        day += timedelta(days=(slot.weekday - day.weekday()) % 7)
        while day <= slot.effective_end:
            key = (slot.pk, day)
            previous = existing.get(key)
            if not previous or (previous.starts_at > now and not previous.cancelled):
                row = occurrence(slot.subject, day, slot.start_time, slot.end_time, schedule=slot)
                if row.starts_at > now:
                    planned[key] = row
            day += timedelta(days=7)

    replacing = {key: row for key, row in existing.items() if row.starts_at > now and not row.cancelled}
    protected = set(ScheduledOccurrence.objects.filter(
        pk__in=[row.pk for row in replacing.values()], meetings__isnull=False,
    ).values_list('pk', flat=True))
    for key, previous in replacing.items():
        replacement = planned.get(key)
        if previous.pk in protected and (
            not replacement or (previous.starts_at, previous.ends_at) != (replacement.starts_at, replacement.ends_at)
        ):
            raise serializers.ValidationError({'detail': 'Cancel the preparation before changing this class date.', 'schedule_id': key[0]})
    if term.status == AcademicTerm.Status.DRAFT and not planned:
        raise serializers.ValidationError({'detail': 'Add at least one weekly slot with a future class date before publishing.'})
    if planned:
        validate_conflicts(planned.values(), reserved_dates(term.organization_id).filter(
            ends_at__gt=min(row.starts_at for row in planned.values()),
            starts_at__lt=max(row.ends_at for row in planned.values()),
        ).exclude(pk__in=[row.pk for row in replacing.values()]))
    for key, old in replacing.items():
        new = planned.pop(key, None)
        if new is None:
            old.delete()
        elif (old.starts_at, old.ends_at) != (new.starts_at, new.ends_at):
            old.starts_at, old.ends_at = new.starts_at, new.ends_at
            old.revision += 1
            old.save(update_fields=['starts_at', 'ends_at', 'revision'])
    ScheduledOccurrence.objects.bulk_create(planned.values())
    for slot in changed:
        slot.dirty = False
        slot.save(update_fields=['dirty'])
    if term.status == AcademicTerm.Status.DRAFT:
        term.status = AcademicTerm.Status.ACTIVE
        term.save(update_fields=['status'])
