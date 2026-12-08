from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AcademicTerm, ClassSchedule, ClassroomSession, Organization, ScheduledOccurrence, ScheduleStation, Subject, User
from .permissions import IsOrganizationAdmin, IsOrganizationUser
from .serializers import AcademicTermSerializer, SubjectSerializer
from .scheduled_sessions import lock_organization, preparation_blocker, station_for, term_boundary_issue
from .session_preparation import expire_prepared_sessions
from .timetable import check_subject, occurrence, publish, reserved_dates, validate_conflicts
from .views import _log_activity


class SlotInput(serializers.ModelSerializer):
    class Meta:
        model = ClassSchedule
        fields = ('weekday', 'start_time', 'end_time', 'effective_start', 'effective_end')
        extra_kwargs = {'effective_start': {'required': False}, 'effective_end': {'required': False}}

    def validate(self, attrs):
        term = self.context['term']
        attrs.setdefault('effective_start', term.start_date)
        attrs.setdefault('effective_end', term.end_date)
        if not term.start_date <= attrs['effective_start'] <= attrs['effective_end'] <= term.end_date:
            raise serializers.ValidationError({'effective_end': 'Choose dates within the selected term.'})
        if attrs['end_time'] <= attrs['start_time']:
            raise serializers.ValidationError({'end_time': 'End time must be later than start time.'})
        return attrs


class MakeupInput(serializers.Serializer):
    date = serializers.DateField()
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()

    def validate(self, attrs):
        term = self.context['term']
        if not term.start_date <= attrs['date'] <= term.end_date:
            raise serializers.ValidationError({'date': 'Choose a date within the selected term.'})
        if attrs['end_time'] <= attrs['start_time']:
            raise serializers.ValidationError({'end_time': 'End time must be later than start time.'})
        return attrs


class ScheduleDraftInput(serializers.Serializer):
    subject_id = serializers.IntegerField(required=False, min_value=1)
    slots = SlotInput(many=True, allow_empty=False, max_length=21)


class ScheduleWeekInput(serializers.Serializer):
    start = serializers.DateField()


def class_data(subject):
    return {
        'id': subject.pk, 'code': subject.subject_code, 'name': subject.subject_name,
        'section': subject.section, 'classroom': subject.classroom_id, 'room': subject.classroom.room_code,
        'teacher_id': subject.teacher_id, 'teacher': subject.teacher.get_full_name() or subject.teacher.username,
    }


def date_data(row, *, can_manage=True):
    zone = ZoneInfo(row.subject.academic_term.timezone)
    return {
        'id': row.pk, 'subject': class_data(row.subject), 'date': row.local_date,
        'starts_at': row.starts_at.astimezone(zone).isoformat(), 'ends_at': row.ends_at.astimezone(zone).isoformat(),
        'revision': row.revision, 'cancelled': row.cancelled, 'makeup': row.schedule_id is None,
        'can_cancel': can_manage and not row.cancelled and row.starts_at > timezone.now(),
    }


def published_dates(rows):
    return rows.select_related(
        'subject__academic_term', 'subject__classroom', 'subject__teacher',
    ).order_by('starts_at', 'pk')


class TermScheduleView(APIView):
    permission_classes = [IsOrganizationAdmin]

    def get_term(self, request, pk, *, write=False):
        organization_id = request.user.organization_id
        if write:
            get_object_or_404(Organization.objects.select_for_update(), pk=organization_id)
        term = get_object_or_404(AcademicTerm, pk=pk, organization_id=organization_id)
        if write and (blocker := term_boundary_issue(term, timezone.now())):
            raise serializers.ValidationError({'detail': blocker[1]})
        return term

    @staticmethod
    def slots(term):
        return ClassSchedule.objects.filter(subject__academic_term=term).select_related(
            'subject__academic_term', 'subject__classroom', 'subject__teacher',
        ).order_by('weekday', 'start_time', 'pk')

    def get(self, request, pk):
        term = self.get_term(request, pk)
        subjects = Subject.objects.filter(academic_term=term, archived_at__isnull=True).select_related(
            'classroom', 'teacher',
        ).annotate(
            has_published_slots=Exists(ClassSchedule.objects.filter(subject_id=OuterRef('pk'), dirty=False)),
            has_dates=Exists(ScheduledOccurrence.objects.filter(subject_id=OuterRef('pk'))),
            has_sessions=Exists(Subject.objects.filter(pk=OuterRef('pk'), sessions__isnull=False)),
        ).order_by('subject_code', 'section', 'pk')
        slots = list(self.slots(term).filter(Q(removed=False) | Q(dirty=True)))
        classes = {subject.pk: {**class_data(subject), 'editable': (
            term.status != AcademicTerm.Status.CLOSED and not (subject.has_published_slots or subject.has_dates or subject.has_sessions)
        )} for subject in subjects}
        return Response({
            'classes': list(classes.values()),
            'slots': [{**SlotInput(slot).data, 'id': slot.pk, 'subject': classes.get(slot.subject_id, class_data(slot.subject)),
                       'dirty': slot.dirty, 'removed': slot.removed} for slot in slots],
            'draft_count': sum(slot.dirty for slot in slots),
        })

    @transaction.atomic
    def post(self, request, pk):
        term = self.get_term(request, pk, write=True)
        draft = ScheduleDraftInput(data=request.data, context={'term': term})
        draft.is_valid(raise_exception=True)
        if 'subject_id' in draft.validated_data:
            subject = get_object_or_404(Subject, pk=draft.validated_data['subject_id'], academic_term=term)
        else:
            fields = request.data.get('class')
            if not isinstance(fields, dict):
                raise serializers.ValidationError({'detail': 'Enter the class details.'})
            class_input = SubjectSerializer(data={**fields, 'academic_term': term.pk}, context={'request': request})
            class_input.is_valid(raise_exception=True)
            subject = class_input.save()
        check_subject(subject)
        slots = [ClassSchedule.objects.get_or_create(subject=subject, removed=False, **values)[0]
                 for values in draft.validated_data['slots']]
        return Response({'subject_id': subject.pk, 'slot_ids': [slot.pk for slot in slots]}, status=status.HTTP_201_CREATED)


class SlotDetailView(TermScheduleView):
    http_method_names = ['patch', 'delete', 'options']

    @transaction.atomic
    def patch(self, request, pk, slot_pk):
        term = self.get_term(request, pk, write=True)
        slot = get_object_or_404(self.slots(term), pk=slot_pk, removed=False)
        form = SlotInput(slot, data=request.data, context={'term': term})
        form.is_valid(raise_exception=True)
        form.save(dirty=True)
        return Response(form.data)

    @transaction.atomic
    def delete(self, request, pk, slot_pk):
        term = self.get_term(request, pk, write=True)
        slot = get_object_or_404(self.slots(term), pk=slot_pk)
        if not slot.occurrences.exists():
            slot.delete()
        else:
            slot.removed = slot.dirty = True
            slot.save(update_fields=['removed', 'dirty'])
        return Response(status=status.HTTP_204_NO_CONTENT)


class PublishScheduleView(TermScheduleView):
    http_method_names = ['post', 'options']

    @transaction.atomic
    def post(self, request, pk):
        term = self.get_term(request, pk, write=True)
        publish(term, list(self.slots(term)))
        return Response({'status': term.status})


class ScheduledWeekView(TermScheduleView):
    def get(self, request, pk):
        term = self.get_term(request, pk)
        form = ScheduleWeekInput(data=request.query_params)
        form.is_valid(raise_exception=True)
        start = form.validated_data['start']
        try:
            end = start + timedelta(days=6)
        except OverflowError:
            raise serializers.ValidationError({'start': 'Choose a valid week start date.'})
        rows = published_dates(ScheduledOccurrence.objects.filter(
            subject__academic_term=term, local_date__range=(start, end),
        )).annotate(has_meeting=Exists(ClassroomSession.objects.filter(occurrence_id=OuterRef('pk'))))
        editable = not term_boundary_issue(term, timezone.now())
        return Response([date_data(row, can_manage=editable and not row.has_meeting) for row in rows])


class ScheduledDatesView(TermScheduleView):
    def get(self, request, pk, subject_pk):
        term = self.get_term(request, pk)
        subject = get_object_or_404(Subject, pk=subject_pk, academic_term=term)
        return Response([date_data(row) for row in published_dates(subject.scheduled_dates.all())])

    @transaction.atomic
    def post(self, request, pk, subject_pk):
        term = self.get_term(request, pk, write=True)
        subject = get_object_or_404(Subject, pk=subject_pk, academic_term=term)
        check_subject(subject)
        if term.status != AcademicTerm.Status.ACTIVE or not subject.scheduled_dates.filter(schedule__isnull=False).exists():
            raise serializers.ValidationError({'detail': 'Publish this class schedule before adding a makeup class.'})
        form = MakeupInput(data=request.data, context={'term': term})
        form.is_valid(raise_exception=True)
        values = form.validated_data
        row = occurrence(subject, values['date'], values['start_time'], values['end_time'])
        if row.starts_at <= timezone.now():
            raise serializers.ValidationError({'date': 'Choose a date and time in the future.'})
        existing = subject.scheduled_dates.filter(
            schedule__isnull=True, cancelled=False, starts_at=row.starts_at, ends_at=row.ends_at,
        ).first()
        if existing:
            return Response(date_data(existing))
        validate_conflicts([row], reserved_dates(term.organization_id).filter(
            starts_at__lt=row.ends_at, ends_at__gt=row.starts_at,
        ))
        row.save()
        return Response(date_data(row), status=status.HTTP_201_CREATED)


class CancelScheduledDateView(TermScheduleView):
    http_method_names = ['post', 'options']

    @transaction.atomic
    def post(self, request, pk, date_pk):
        term = self.get_term(request, pk, write=True)
        row = get_object_or_404(ScheduledOccurrence, pk=date_pk, subject__academic_term=term)
        if not row.cancelled:
            if row.meetings.exists():
                raise serializers.ValidationError({'detail': 'This class date already has a preparation or meeting.'})
            if row.starts_at <= timezone.now():
                raise serializers.ValidationError({'detail': 'This date has already started.'})
            row.cancelled = True
            row.revision += 1
            row.save(update_fields=['cancelled', 'revision'])
        return Response(date_data(row))


class MyScheduleView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        now = timezone.now()
        expire_prepared_sessions(organization_id=request.user.organization_id)
        station = station_for(request.user)
        meetings = {
            meeting.occurrence_id: meeting for meeting in ClassroomSession.objects.filter(
                user=request.user, occurrence__isnull=False,
            ).order_by('pk')
        }
        rows = ScheduledOccurrence.objects.filter(
            subject__teacher=request.user, subject__archived_at__isnull=True,
            subject__classroom__organization_id=request.user.organization_id,
            subject__academic_term__organization_id=request.user.organization_id,
            subject__academic_term__status=AcademicTerm.Status.ACTIVE,
        ).select_related('subject__academic_term', 'subject__classroom', 'subject__teacher').order_by('starts_at', 'pk')
        if request.user.role != User.Role.TEACHER:
            return Response([])
        payload = []
        for row in rows.filter(ends_at__gte=now - timedelta(days=2), starts_at__lte=now + timedelta(days=2)):
            if row.local_date != now.astimezone(ZoneInfo(row.subject.academic_term.timezone)).date():
                continue
            meeting = meetings.get(row.pk)
            row_station = station_for(request.user, classroom_id=row.subject.classroom_id) if station else None
            blocker = (
                preparation_blocker(row_station, row, now)
                if row_station and not row.cancelled
                else (('station_unavailable', 'No active processing station is assigned to this classroom.') if station and not row.cancelled else None)
            )
            payload.append({
                **date_data(row, can_manage=False),
                'blocker': {'code': blocker[0], 'detail': blocker[1]} if blocker else None,
                'meeting_id': meeting.pk if meeting else None,
                'meeting_status': ('ended' if meeting.ended_at else 'live' if meeting.started_at else 'preparing') if meeting else None,
            })
        return Response(payload)


class TeacherTimetableView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        if request.user.role != User.Role.TEACHER:
            return Response({
                'terms': [],
                'selected_term': None,
                'slots': [],
                'week_start': None,
                'week_dates': [],
            })

        terms = list(
            AcademicTerm.objects.filter(
                organization_id=request.user.organization_id,
                status=AcademicTerm.Status.ACTIVE,
            ).order_by('-start_date', 'pk')
        )
        if not terms:
            return Response({
                'terms': [],
                'selected_term': None,
                'slots': [],
                'week_start': None,
                'week_dates': [],
            })

        term_param = request.query_params.get('term', '').strip()
        if term_param:
            if not term_param.isdigit():
                raise serializers.ValidationError({'term': 'Select a valid academic term.'})
            selected_term = next((item for item in terms if item.pk == int(term_param)), None)
            if selected_term is None:
                return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        else:
            now = timezone.now()
            assigned_term_ids = set(
                Subject.objects.filter(
                    teacher=request.user,
                    archived_at__isnull=True,
                    academic_term__in=terms,
                ).values_list('academic_term_id', flat=True)
            )
            selected_term = (
                next(
                    (
                        item for item in terms
                        if item.pk in assigned_term_ids
                        and item.end_date >= now.astimezone(ZoneInfo(item.timezone)).date()
                    ),
                    None,
                )
                or next((item for item in terms if item.pk in assigned_term_ids), None)
                or terms[0]
            )

        start_param = request.query_params.get('start', '').strip()
        if start_param:
            week_input = ScheduleWeekInput(data={'start': start_param})
            week_input.is_valid(raise_exception=True)
            week_start = week_input.validated_data['start']
        else:
            local_today = timezone.now().astimezone(ZoneInfo(selected_term.timezone)).date()
            week_start = local_today - timedelta(days=local_today.weekday())

        slot_rows = ClassSchedule.objects.filter(
            subject__academic_term=selected_term,
            subject__teacher=request.user,
            subject__archived_at__isnull=True,
            removed=False,
            dirty=False,
        ).select_related(
            'subject__academic_term', 'subject__classroom', 'subject__teacher',
        ).order_by('weekday', 'start_time', 'pk')

        meetings = {
            meeting.occurrence_id: meeting
            for meeting in ClassroomSession.objects.filter(
                user=request.user,
                occurrence__isnull=False,
            ).order_by('pk')
        }
        week_rows = published_dates(
            ScheduledOccurrence.objects.filter(
                subject__academic_term=selected_term,
                subject__teacher=request.user,
                subject__archived_at__isnull=True,
                local_date__range=(week_start, week_start + timedelta(days=6)),
            )
        )
        week_dates = []
        for row in week_rows:
            meeting = meetings.get(row.pk)
            week_dates.append({
                **date_data(row, can_manage=False),
                'meeting_id': meeting.pk if meeting else None,
                'meeting_status': (
                    'ended' if meeting.ended_at else 'live' if meeting.started_at else 'preparing'
                ) if meeting else None,
            })

        return Response({
            'terms': AcademicTermSerializer(terms, many=True).data,
            'selected_term': AcademicTermSerializer(selected_term).data,
            'slots': [
                {**SlotInput(slot).data, 'id': slot.pk, 'subject': class_data(slot.subject)}
                for slot in slot_rows
            ],
            'week_start': week_start.isoformat(),
            'week_dates': week_dates,
        })


class SchedulePilotView(APIView):
    permission_classes = [IsOrganizationUser]

    def _has_configured_station(self, organization_id):
        has_org_station = ScheduleStation.objects.filter(
            organization_id=organization_id, is_active=True,
        ).exclude(key_hash='').exists()
        return bool(has_org_station or (settings.SCHEDULED_STATION_ENABLED and settings.PIPELINE_API_KEY))

    def get(self, request):
        return Response({
            'enabled': station_for(request.user) is not None,
            'configured': self._has_configured_station(request.user.organization_id),
            'server_now': timezone.now(),
        })

    def post(self, request):
        if request.user.role != User.Role.ORG_ADMIN:
            self.permission_denied(request, message='Only the organization admin can enable scheduled starts.')
        if not self._has_configured_station(request.user.organization_id):
            raise serializers.ValidationError({'detail': 'Register an active edge station or ask IT to configure the pilot processing station first.'})
        expire_prepared_sessions(organization_id=request.user.organization_id)
        with transaction.atomic():
            lock_organization(request.user.organization_id)
            if not station_for(request.user):
                if ClassroomSession.objects.filter(
                    subject__classroom__organization_id=request.user.organization_id, ended_at__isnull=True,
                ).exists():
                    raise serializers.ValidationError({'detail': 'End or cancel the organization’s open sessions before enabling scheduled starts.'})
                if not reserved_dates(request.user.organization_id).filter(ends_at__gt=timezone.now()).exists():
                    raise serializers.ValidationError({'detail': 'Publish a schedule with upcoming classes first.'})
                existing_station = ScheduleStation.objects.filter(
                    organization_id=request.user.organization_id, is_active=True,
                ).order_by('pk').first()
                if existing_station is not None:
                    existing_station.scheduled_enabled = True
                    existing_station.save(update_fields=['scheduled_enabled'])
                else:
                    ScheduleStation.objects.create(
                        organization_id=request.user.organization_id,
                        name='Primary Station',
                        scheduled_enabled=True,
                    )
        return Response({'enabled': True, 'configured': True})


class AcademicTermCloseView(TermScheduleView):
    http_method_names = ['post', 'options']

    def post(self, request, pk):
        expire_prepared_sessions(organization_id=request.user.organization_id)
        with transaction.atomic():
            lock_organization(request.user.organization_id)
            term = self.get_term(request, pk)
            if term.status == AcademicTerm.Status.CLOSED:
                return Response(AcademicTermSerializer(term).data)
            if term.status != AcademicTerm.Status.ACTIVE:
                raise serializers.ValidationError({'detail': 'Only a published term can be closed.'})
            if ClassroomSession.objects.filter(
                subject__academic_term=term, started_at__isnull=True, ended_at__isnull=True,
            ).exists():
                raise serializers.ValidationError({'detail': 'Cancel the term’s open preparations or wait for them to expire before closing.'})
            term.status = AcademicTerm.Status.CLOSED
            term.save(update_fields=['status'])
            _log_activity(request, f'Closed academic term {term.pk} ({term.name}).')
        return Response(AcademicTermSerializer(term).data)


class AcademicTermExtendView(TermScheduleView):
    http_method_names = ['post', 'options']

    @transaction.atomic
    def post(self, request, pk):
        lock_organization(request.user.organization_id)
        term = self.get_term(request, pk)
        if term.status != AcademicTerm.Status.ACTIVE:
            raise serializers.ValidationError({'detail': 'Only a published, open term can be extended.'})
        end_date = serializers.DateField().run_validation(request.data.get('end_date', serializers.empty))
        today = timezone.now().astimezone(ZoneInfo(term.timezone)).date()
        if end_date <= term.end_date or end_date < today or (end_date - term.start_date).days > 731:
            raise serializers.ValidationError({'end_date': 'Choose a later date within two years of the original term start.'})
        term.end_date = end_date
        term.save(update_fields=['end_date'])
        _log_activity(request, f'Extended academic term {term.pk} ({term.name}) to {end_date}.')
        return Response(AcademicTermSerializer(term).data)


class TermCopyInput(AcademicTermSerializer):
    subject_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=False)

    class Meta(AcademicTermSerializer.Meta):
        fields = (*AcademicTermSerializer.Meta.fields, 'subject_ids')


class AcademicTermCopyView(TermScheduleView):
    http_method_names = ['post', 'options']

    @transaction.atomic
    def post(self, request, pk):
        lock_organization(request.user.organization_id)
        original = self.get_term(request, pk)
        form = TermCopyInput(data=request.data, context={'request': request})
        form.is_valid(raise_exception=True)
        ids = set(form.validated_data['subject_ids'])
        offerings = list(Subject.objects.filter(pk__in=ids, academic_term=original, archived_at__isnull=True)
                         .select_related('classroom', 'teacher', 'academic_term'))
        if len(offerings) != len(ids):
            raise serializers.ValidationError({'subject_ids': 'Select classes from the source term.'})
        # Save only the term fields through the same validation and uniqueness path as Create Term.
        form.validated_data.pop('subject_ids')
        draft = form.save(organization=request.user.organization, timezone=form.validated_data.get('timezone', original.timezone))
        if (draft.end_date - draft.start_date).days > 731:
            raise serializers.ValidationError({'end_date': 'A term can span at most two years.'})
        copied = {}
        for subject in offerings:
            check_subject(subject)
            copied[subject.pk] = Subject.objects.create(
                academic_term=draft, classroom=subject.classroom, teacher=subject.teacher,
                section=subject.section, subject_code=subject.subject_code, subject_name=subject.subject_name,
            )
        slots = []
        for slot in self.slots(original).filter(subject_id__in=ids, removed=False):
            start = draft.start_date + (slot.effective_start - original.start_date)
            end = draft.end_date if slot.effective_end == original.end_date else min(
                draft.end_date, draft.start_date + (slot.effective_end - original.start_date),
            )
            first_meeting = start + timedelta(days=(slot.weekday - start.weekday()) % 7)
            if start < draft.start_date or first_meeting > end:
                raise serializers.ValidationError({'end_date': f'{slot.subject.subject_code} · {slot.subject.section} has a weekly slot outside the new dates. Adjust the new term or deselect that class.'})
            slots.append(ClassSchedule(subject=copied[slot.subject_id], weekday=slot.weekday,
                                       start_time=slot.start_time, end_time=slot.end_time,
                                       effective_start=start, effective_end=end))
        ClassSchedule.objects.bulk_create(slots)
        _log_activity(request, f'Copied {len(copied)} classes from academic term {original.pk} to draft term {draft.pk}.')
        return Response(AcademicTermSerializer(draft).data, status=status.HTTP_201_CREATED)
