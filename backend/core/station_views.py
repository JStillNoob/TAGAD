from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .edge_stations import generate_station_key, station_is_online
from .models import Classroom, ClassroomSession, ScheduleStation, SystemLog
from .permissions import CanManageInfrastructure
from .request_metadata import request_ip
from .scheduled_sessions import lock_organization


def _log_station_activity(request, message):
    SystemLog.objects.create(
        user=request.user,
        activity=message,
        ip_address=request_ip(request),
    )


def _station_payload(station, *, raw_key=None):
    assigned = list(
        station.classrooms.filter(archived_at__isnull=True)
        .order_by('room_code', 'pk')
        .values('id', 'room_code'),
    )
    if not station.is_active:
        runtime_status = 'inactive'
    elif station_is_online(station):
        runtime_status = 'online'
    else:
        runtime_status = 'offline'
    payload = {
        'id': station.pk,
        'name': station.name,
        'is_active': station.is_active,
        'scheduled_enabled': station.scheduled_enabled,
        'key_prefix': station.key_prefix,
        'has_key': bool(station.key_hash),
        'status': runtime_status,
        'last_seen_at': station.last_seen_at.isoformat() if station.last_seen_at else None,
        'created_at': station.created_at.isoformat() if station.created_at else None,
        'classrooms': assigned,
    }
    if raw_key is not None:
        payload['station_key'] = raw_key
    return payload


class EdgeStationInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100, trim_whitespace=True)
    classrooms = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        default=list,
        max_length=100,
    )
    scheduled_enabled = serializers.BooleanField(required=False)
    is_active = serializers.BooleanField(required=False)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Enter a name for this processing station.')
        return value

    def validate_classrooms(self, value):
        unique_ids = list(dict.fromkeys(value))
        organization_id = self.context['organization_id']
        valid_ids = set(
            Classroom.objects.filter(
                pk__in=unique_ids,
                organization_id=organization_id,
                archived_at__isnull=True,
            ).values_list('pk', flat=True),
        )
        if len(valid_ids) != len(unique_ids):
            raise serializers.ValidationError('Select active classrooms from your organization.')
        return unique_ids


class EdgeStationListCreateView(APIView):
    permission_classes = [CanManageInfrastructure]

    def get(self, request):
        stations = (
            ScheduleStation.objects.filter(organization_id=request.user.organization_id)
            .prefetch_related('classrooms')
            .order_by('name', 'pk')
        )
        return Response({'results': [_station_payload(station) for station in stations]})

    def post(self, request):
        serializer = EdgeStationInputSerializer(
            data=request.data,
            context={'organization_id': request.user.organization_id},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        raw_key, key_prefix, key_hash = generate_station_key()
        try:
            with transaction.atomic():
                lock_organization(request.user.organization_id)
                if ScheduleStation.objects.filter(
                    organization_id=request.user.organization_id,
                    name__iexact=data['name'],
                ).exists():
                    raise serializers.ValidationError({
                        'name': 'A processing station with this name already exists in your organization.',
                    })
                station = ScheduleStation.objects.create(
                    organization_id=request.user.organization_id,
                    name=data['name'],
                    is_active=True,
                    scheduled_enabled=data.get('scheduled_enabled', False),
                    key_prefix=key_prefix,
                    key_hash=key_hash,
                )
                if data['classrooms']:
                    station.classrooms.set(data['classrooms'])
                _log_station_activity(
                    request,
                    f'Registered edge station {station.pk} ({station.name}).',
                )
        except IntegrityError as error:
            raise serializers.ValidationError({
                'name': 'A processing station with this name already exists in your organization.',
            }) from error
        return Response(_station_payload(station, raw_key=raw_key), status=status.HTTP_201_CREATED)


class EdgeStationDetailView(APIView):
    permission_classes = [CanManageInfrastructure]

    def _get_station(self, request, pk):
        return get_object_or_404(
            ScheduleStation.objects.prefetch_related('classrooms'),
            pk=pk,
            organization_id=request.user.organization_id,
        )

    def get(self, request, pk):
        return Response(_station_payload(self._get_station(request, pk)))

    def patch(self, request, pk):
        station = self._get_station(request, pk)
        serializer = EdgeStationInputSerializer(
            data=request.data,
            partial=True,
            context={'organization_id': request.user.organization_id},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            with transaction.atomic():
                lock_organization(request.user.organization_id)
                station = self._get_station(request, pk)
                if 'name' in data and ScheduleStation.objects.filter(
                    organization_id=request.user.organization_id,
                    name__iexact=data['name'],
                ).exclude(pk=station.pk).exists():
                    raise serializers.ValidationError({
                        'name': 'A processing station with this name already exists in your organization.',
                    })
                if (
                    data.get('is_active') is False
                    or data.get('scheduled_enabled') is False
                ) and ClassroomSession.objects.filter(
                    scheduled_station=station, ended_at__isnull=True,
                ).exists():
                    raise serializers.ValidationError({
                        'detail': 'End or cancel open scheduled sessions on this station first.',
                    })
                update_fields = []
                for field in ('name', 'is_active', 'scheduled_enabled'):
                    if field in data:
                        setattr(station, field, data[field])
                        update_fields.append(field)
                if update_fields:
                    station.save(update_fields=update_fields)
                if 'classrooms' in data:
                    station.classrooms.set(data['classrooms'])
                _log_station_activity(
                    request,
                    f'Updated edge station {station.pk} ({station.name}).',
                )
        except IntegrityError as error:
            raise serializers.ValidationError({
                'name': 'A processing station with this name already exists in your organization.',
            }) from error
        station.refresh_from_db()
        return Response(_station_payload(station))


class EdgeStationRotateKeyView(APIView):
    permission_classes = [CanManageInfrastructure]

    def post(self, request, pk):
        with transaction.atomic():
            lock_organization(request.user.organization_id)
            station = get_object_or_404(
                ScheduleStation.objects.prefetch_related('classrooms'),
                pk=pk,
                organization_id=request.user.organization_id,
            )
            raw_key, key_prefix, key_hash = generate_station_key()
            station.key_prefix = key_prefix
            station.key_hash = key_hash
            station.is_active = True
            station.save(update_fields=['key_prefix', 'key_hash', 'is_active'])
            _log_station_activity(
                request,
                f'Rotated key for edge station {station.pk} ({station.name}).',
            )
        return Response(_station_payload(station, raw_key=raw_key))


class EdgeStationRevokeView(APIView):
    permission_classes = [CanManageInfrastructure]

    def post(self, request, pk):
        with transaction.atomic():
            lock_organization(request.user.organization_id)
            station = get_object_or_404(
                ScheduleStation.objects.prefetch_related('classrooms'),
                pk=pk,
                organization_id=request.user.organization_id,
            )
            if ClassroomSession.objects.filter(
                scheduled_station=station, ended_at__isnull=True,
            ).exists():
                raise serializers.ValidationError({
                    'detail': 'End or cancel open scheduled sessions on this station before revoking its key.',
                })
            station.is_active = False
            station.key_prefix = ''
            station.key_hash = ''
            station.save(update_fields=['is_active', 'key_prefix', 'key_hash'])
            _log_station_activity(
                request,
                f'Revoked key and disabled edge station {station.pk} ({station.name}).',
            )
        return Response(_station_payload(station))
