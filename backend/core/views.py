from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Q, Sum, Value, When
from django.http import HttpResponse
from django.utils.dateparse import parse_date
from django.utils.decorators import method_decorator
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    AcademicTerm,
    Camera,
    Classroom,
    ClassroomSession,
    EngagementAlert,
    EngagementSummary,
    LessonProgress,
    Organization,
    OrganizationSubscription,
    PaymentRecord,
    ScheduleStation,
    ScheduledOccurrence,
    Subject,
    SystemLog,
    User,
)
from .analytics import _percentage, engaged_percentage
from .billing import check_organization_quota, effective_subscription_status, ensure_organization_subscription
from .edge_stations import station_is_online
from .lifecycle import (
    archive_record,
    filter_lifecycle,
    invalidate_sessions_for_user_ids,
    invalidate_user_sessions,
    restore_record,
)
from .permissions import (
    CanAccessClassManagement,
    CanAccessConfigurationLookup,
    CanAccessInfrastructure,
    CanManageInfrastructure,
    CanManageUsers,
    IsOrganizationAdmin,
    IsOrganizationMember,
    IsOrganizationUser,
)
from .pagination import StandardResultsSetPagination, paginated_response
from .session_access import meeting_context, sessions_for_user
from .system_logs import LOG_CATEGORIES, filter_logs_by_category, system_logs_csv_content
from .auth_throttling import (
    clear_login_failures,
    login_throttle_state,
    record_login_failure,
    record_registration_attempt,
    record_security_throttle,
    registration_throttle_state,
    throttle_message,
)
from .request_metadata import request_ip
from .turnstile import turnstile_site_key, verify_turnstile_token
from .serializers import (
    AcademicTermSerializer,
    CameraSerializer,
    ClassManagementQuickSetupSerializer,
    ClassroomSerializer,
    LoginSerializer,
    ManagedOrganizationSerializer,
    ManagedUserSerializer,
    ManagedUserWriteSerializer,
    OrganizationSettingsSerializer,
    PasswordSettingsSerializer,
    ProfileSettingsSerializer,
    RegistrationSerializer,
    SettingsOrganizationSerializer,
    SettingsUserSerializer,
    SubjectSerializer,
    SystemLogSerializer,
    UserSerializer,
)


@method_decorator(csrf_protect, name='dispatch')
class RegistrationView(generics.CreateAPIView):
    permission_classes = [AllowAny]
    serializer_class = RegistrationSerializer

    def create(self, request, *args, **kwargs):
        client_ip = request_ip(request)
        throttle = registration_throttle_state(client_ip)
        if throttle.limited:
            return Response(
                {
                    'detail': throttle_message('registration attempts', throttle.retry_after),
                    'retry_after': throttle.retry_after,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={'Retry-After': str(throttle.retry_after)},
            )
        turnstile_ok, turnstile_error = verify_turnstile_token(
            request.data.get('turnstile_token'),
            client_ip,
        )
        if not turnstile_ok:
            return Response(
                {'detail': turnstile_error},
                status=status.HTTP_400_BAD_REQUEST,
            )
        attempt = record_registration_attempt(client_ip)
        if attempt.newly_limited:
            record_security_throttle(
                request,
                request.data.get('email') or request.data.get('username') or '',
                'Rate-limited repeated account registration attempts.',
                'registration_throttled',
            )
        return super().create(request, *args, **kwargs)


@method_decorator(ensure_csrf_cookie, name='dispatch')
class CsrfView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'detail': 'CSRF cookie set.',
            'turnstile_site_key': turnstile_site_key(),
        })


@method_decorator(csrf_protect, name='dispatch')
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identity = serializer.validated_data['identity']
        client_ip = request_ip(request)
        throttle = login_throttle_state(identity, client_ip)
        if throttle.limited:
            return Response(
                {
                    'detail': throttle_message('sign-in attempts', throttle.retry_after),
                    'retry_after': throttle.retry_after,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={'Retry-After': str(throttle.retry_after)},
            )
        turnstile_ok, turnstile_error = verify_turnstile_token(
            request.data.get('turnstile_token'),
            client_ip,
        )
        if not turnstile_ok:
            return Response(
                {'detail': turnstile_error},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = authenticate(
            request=request,
            username=identity,
            password=serializer.validated_data['password'],
        )
        if user is None:
            throttle = record_login_failure(identity, client_ip)
            if throttle.newly_limited:
                record_security_throttle(
                    request,
                    identity,
                    'Sign-in temporarily restricted after repeated failed attempts.',
                    'login_throttled',
                )
            return Response(
                {'detail': 'Invalid credentials.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        clear_login_failures(identity, client_ip)
        login(request, user)
        _log_activity(request, 'Logged in.')
        return Response(UserSerializer(user).data)


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class AccountSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        organization = request.user.organization
        return Response({
            'user': SettingsUserSerializer(request.user).data,
            'organization': (
                SettingsOrganizationSerializer(organization).data
                if organization else None
            ),
            'can_edit_organization': bool(
                organization and request.user.role == User.Role.ORG_ADMIN
            ),
        })


class ProfileSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request):
        serializer = ProfileSettingsSerializer(
            request.user,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        _log_activity(request, 'Updated own profile.')
        return Response(SettingsUserSerializer(user).data)


class OrganizationSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request):
        if request.user.role != User.Role.ORG_ADMIN or not request.user.organization_id:
            return Response(
                {'detail': 'Only an organization administrator can edit organization settings.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = OrganizationSettingsSerializer(
            request.user.organization,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        organization = serializer.save()
        _log_activity(request, 'Updated organization contact details.')
        return Response(SettingsOrganizationSerializer(organization).data)


class PasswordSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PasswordSettingsSerializer(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        update_session_auth_hash(request, user)
        _log_activity(request, 'Changed own password.')
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name='dispatch')
class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        _log_activity(request, 'Logged out.')
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _request_ip(request):
    return request_ip(request)


def _log_user_change(request, action, user):
    _log_activity(
        request,
        f'{action} user account {user.pk} ({user.username}).',
    )


def _log_activity(request, activity):
    SystemLog.objects.create(
        user=request.user,
        activity=activity,
        ip_address=_request_ip(request),
    )


class SystemLogMixin:
    permission_classes = [IsOrganizationMember]

    def get_filtered_logs(self):
        logs = SystemLog.objects.select_related(
            'user', 'user__organization',
        ).order_by('-logged_at', '-id')
        user = self.request.user
        if user.role == User.Role.ORG_ADMIN:
            logs = logs.filter(user__organization=user.organization)
        else:
            logs = logs.filter(user=user)

        search = self.request.query_params.get('search', '').strip()
        if search:
            logs = logs.filter(
                Q(user__username__icontains=search)
                | Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(activity__icontains=search)
                | Q(ip_address__icontains=search)
            )

        category = self.request.query_params.get('category', '').strip().lower()
        if category:
            if category not in LOG_CATEGORIES:
                raise serializers.ValidationError({'category': 'Select a valid log category.'})
            logs = filter_logs_by_category(logs, category)

        for parameter, lookup in (
            ('date_from', 'logged_at__date__gte'),
            ('date_to', 'logged_at__date__lte'),
        ):
            value = self.request.query_params.get(parameter, '').strip()
            if value:
                parsed = parse_date(value)
                if parsed is None:
                    raise serializers.ValidationError({parameter: 'Use YYYY-MM-DD format.'})
                logs = logs.filter(**{lookup: parsed})

        return logs


class SystemLogListView(SystemLogMixin, generics.ListAPIView):
    serializer_class = SystemLogSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.get_filtered_logs()


class SystemLogCsvView(SystemLogMixin, APIView):
    def get(self, request):
        logs = self.get_filtered_logs()[:5000]
        response = HttpResponse(
            system_logs_csv_content(logs),
            content_type='text/csv; charset=utf-8',
        )
        today = timezone.localdate().isoformat()
        response['Content-Disposition'] = f'attachment; filename="tagad-system-logs-{today}.csv"'
        return response


class UserManagementMixin:
    permission_classes = [CanManageUsers]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        users = User.objects.select_related('organization').order_by(
            'first_name', 'last_name', 'username',
        )
        if self.request.user.role == User.Role.SYSTEM_ADMIN:
            users = users.filter(role=User.Role.ORG_ADMIN)
        else:
            users = users.filter(
                organization=self.request.user.organization,
                role__in=(User.Role.TEACHER, User.Role.IT_ADMIN),
            )
        search = self.request.query_params.get('search', '').strip()
        if search:
            users = users.filter(
                Q(username__icontains=search)
                | Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        role = self.request.query_params.get('role', '').strip()
        if role:
            users = users.filter(role=role)
        user_status = self.request.query_params.get('status', '').strip()
        if user_status:
            users = users.filter(status=user_status)
        return users

    def get_serializer_class(self):
        if self.request.method in ('GET', 'HEAD', 'OPTIONS'):
            return ManagedUserSerializer
        return ManagedUserWriteSerializer


class UserListCreateView(UserManagementMixin, generics.ListCreateAPIView):
    def perform_create(self, serializer):
        user = serializer.save()
        _log_user_change(self.request, 'Created', user)


class UserDetailView(UserManagementMixin, generics.RetrieveUpdateDestroyAPIView):
    def perform_update(self, serializer):
        was_inactive = serializer.instance.status == User.Status.INACTIVE
        user = serializer.save()
        action = 'Reactivated' if was_inactive and user.status == User.Status.ACTIVE else 'Updated'
        if user.status == User.Status.INACTIVE:
            invalidate_user_sessions(user)
        _log_user_change(self.request, action, user)

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        if user == request.user:
            raise serializers.ValidationError({
                'detail': 'You cannot deactivate your own account.',
            })
        if (
            user.role == User.Role.SYSTEM_ADMIN
            and user.status == User.Status.ACTIVE
            and not User.objects.filter(
                role=User.Role.SYSTEM_ADMIN,
                status=User.Status.ACTIVE,
                is_active=True,
            ).exclude(pk=user.pk).exists()
        ):
            raise serializers.ValidationError({
                'detail': 'At least one active System Administrator is required.',
            })
        if user.sessions.filter(ended_at__isnull=True).exists():
            raise serializers.ValidationError({
                'detail': 'End this user’s active classroom session before deactivating the account.',
            })
        if user.status != User.Status.INACTIVE or user.is_active:
            user.status = User.Status.INACTIVE
            user.is_active = False
            user.save(update_fields=['status', 'is_active'])
            invalidate_user_sessions(user)
            _log_user_change(request, 'Deactivated', user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationListView(APIView):
    permission_classes = [CanManageUsers]

    def get(self, request):
        if request.user.role != User.Role.SYSTEM_ADMIN:
            return Response(status=status.HTTP_403_FORBIDDEN)
        organizations = filter_lifecycle(
            Organization.objects.order_by('organization_name', 'pk'),
            request.query_params.get('lifecycle'),
        )
        if request.query_params.get('lifecycle', 'active') in ('', 'active'):
            organizations = organizations.filter(status=Organization.Status.ACTIVE)
        search = request.query_params.get('search', '').strip()
        if search:
            organizations = organizations.filter(
                Q(organization_name__icontains=search)
                | Q(organization_code__icontains=search)
            )
        return paginated_response(
            request,
            organizations,
            lambda page: ManagedOrganizationSerializer(page, many=True).data,
        )

    def post(self, request):
        if request.user.role != User.Role.SYSTEM_ADMIN:
            return Response(status=status.HTTP_403_FORBIDDEN)
        serializer = ManagedOrganizationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        organization = serializer.save()
        ensure_organization_subscription(
            organization,
            status=OrganizationSubscription.Status.SUSPENDED,
            suspended_reason='Initial subscription payment required to activate your organization.',
        )
        _log_activity(
            request,
            f'Created organization {organization.pk} ({organization.organization_code}).',
        )
        return Response(
            ManagedOrganizationSerializer(organization).data,
            status=status.HTTP_201_CREATED,
        )


class OrganizationDetailView(APIView):
    permission_classes = [CanManageUsers]

    def patch(self, request, pk):
        if request.user.role != User.Role.SYSTEM_ADMIN:
            return Response(status=status.HTTP_403_FORBIDDEN)
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = ManagedOrganizationSerializer(
            organization,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        organization = serializer.save()
        _log_activity(
            request,
            f'Updated organization {organization.pk} ({organization.organization_code}).',
        )
        return Response(ManagedOrganizationSerializer(organization).data)


class OrganizationLifecycleView(APIView):
    permission_classes = [CanManageUsers]

    def _organization(self, request, pk):
        return Organization.objects.filter(pk=pk).first()

    def delete(self, request, pk):
        if request.user.role != User.Role.SYSTEM_ADMIN:
            return Response(status=status.HTTP_403_FORBIDDEN)
        organization = self._organization(request, pk)
        if organization is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if ClassroomSession.objects.filter(
            subject__classroom__organization=organization,
            ended_at__isnull=True,
        ).exists():
            raise serializers.ValidationError({
                'detail': 'End every active classroom session before archiving this organization.',
            })
        if archive_record(organization, request.user):
            organization.status = Organization.Status.INACTIVE
            organization.save(update_fields=['status'])
            invalidate_sessions_for_user_ids(
                organization.users.values_list('pk', flat=True),
            )
            _log_activity(
                request,
                f'Archived organization {organization.pk} ({organization.organization_code}).',
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def post(self, request, pk):
        if request.user.role != User.Role.SYSTEM_ADMIN:
            return Response(status=status.HTTP_403_FORBIDDEN)
        organization = self._organization(request, pk)
        if organization is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if restore_record(organization):
            organization.status = Organization.Status.ACTIVE
            organization.save(update_fields=['status'])
            _log_activity(
                request,
                f'Restored organization {organization.pk} ({organization.organization_code}).',
            )
        return Response(ManagedOrganizationSerializer(organization).data)


class UserOptionsView(APIView):
    permission_classes = [CanManageUsers]

    def get(self, request):
        roles = (
            [(User.Role.ORG_ADMIN, User.Role.ORG_ADMIN.label)]
            if request.user.role == User.Role.SYSTEM_ADMIN
            else [
                (User.Role.TEACHER, User.Role.TEACHER.label),
                (User.Role.IT_ADMIN, User.Role.IT_ADMIN.label),
            ]
        )

        return Response({
            'roles': [
                {'value': value, 'label': label}
                for value, label in roles
            ],
            'statuses': [
                {'value': value, 'label': label}
                for value, label in User.Status.choices
            ],
        })


def _selected_first(queryset, selected, *ordering):
    if selected.isdigit():
        return queryset.annotate(
            _selected_order=Case(
                When(pk=int(selected), then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            ),
        ).order_by('_selected_order', *ordering)
    return queryset.order_by(*ordering)


class ConfigurationLookupView(APIView):
    permission_classes = [CanAccessConfigurationLookup]

    def get(self, request):
        kind = request.query_params.get('kind', '').strip()
        if request.user.role == User.Role.SYSTEM_ADMIN and kind != 'organizations':
            return Response(status=status.HTTP_403_FORBIDDEN)
        if request.user.role == User.Role.IT_ADMIN and kind != 'classrooms':
            return Response(status=status.HTTP_403_FORBIDDEN)
        search = request.query_params.get('search', '').strip()
        selected = request.query_params.get('selected', '').strip() if not search else ''
        organization = request.query_params.get('organization', '').strip()

        if kind == 'organizations':
            queryset = Organization.objects.filter(
                status=Organization.Status.ACTIVE,
                archived_at__isnull=True,
            )
            if request.user.role == User.Role.ORG_ADMIN:
                queryset = queryset.filter(pk=request.user.organization_id)
            if search:
                queryset = queryset.filter(
                    Q(organization_name__icontains=search)
                    | Q(organization_code__icontains=search)
                )
            queryset = _selected_first(queryset, selected, 'organization_name', 'pk')
            serialize = lambda page: [
                {
                    'id': item.pk,
                    'label': item.organization_name,
                    'code': item.organization_code,
                }
                for item in page
            ]
        elif kind == 'classrooms':
            queryset = Classroom.objects.filter(
                organization__status=Organization.Status.ACTIVE,
                organization__archived_at__isnull=True,
                archived_at__isnull=True,
            ).select_related('organization').prefetch_related('cameras')
            if request.user.role in (User.Role.ORG_ADMIN, User.Role.IT_ADMIN):
                queryset = queryset.filter(organization=request.user.organization)
            if organization.isdigit():
                queryset = queryset.filter(organization_id=int(organization))
            if search:
                queryset = queryset.filter(
                    Q(room_code__icontains=search)
                    | Q(building__icontains=search)
                    | Q(organization__organization_name__icontains=search)
                )
            queryset = _selected_first(queryset, selected, 'room_code', 'pk')
            serialize = lambda page: [
                {
                    'id': item.pk,
                    'label': f'{item.room_code} — {item.organization.organization_name}',
                    'room_code': item.room_code,
                    'building': item.building,
                    'organization': item.organization_id,
                    'camera_positions': [
                        camera.position
                        for camera in item.cameras.all()
                        if not camera.is_archived
                    ],
                }
                for item in page
            ]
        elif kind == 'teachers':
            queryset = User.objects.filter(
                role=User.Role.TEACHER,
                status=User.Status.ACTIVE,
                is_active=True,
                organization__status=Organization.Status.ACTIVE,
            ).select_related('organization')
            if request.user.role == User.Role.ORG_ADMIN:
                queryset = queryset.filter(organization=request.user.organization)
            if organization.isdigit():
                queryset = queryset.filter(organization_id=int(organization))
            if search:
                queryset = queryset.filter(
                    Q(username__icontains=search)
                    | Q(email__icontains=search)
                    | Q(first_name__icontains=search)
                    | Q(last_name__icontains=search)
                )
            queryset = _selected_first(queryset, selected, 'first_name', 'last_name', 'username')
            serialize = lambda page: [
                {
                    'id': item.pk,
                    'label': item.get_full_name() or item.username,
                    'username': item.username,
                    'organization': item.organization_id,
                }
                for item in page
            ]
        else:
            raise serializers.ValidationError({
                'kind': 'Choose organizations, classrooms, or teachers.',
            })

        return paginated_response(request, queryset, serialize)


def _parse_positive_int(value):
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _apply_ordering(queryset, raw_ordering, ordering_map, default_ordering):
    key = (raw_ordering or '').strip()
    fields = ordering_map.get(key, default_ordering)
    return queryset.order_by(*fields)


CLASSROOM_ORDERING_MAP = {
    'room_code': ('room_code', 'pk'),
    '-room_code': ('-room_code', '-pk'),
    'building': ('building', 'room_code', 'pk'),
    '-building': ('-building', 'room_code', 'pk'),
    'capacity': ('capacity', 'room_code', 'pk'),
    '-capacity': ('-capacity', 'room_code', 'pk'),
    'subject_count': ('_subject_count', 'room_code', 'pk'),
    '-subject_count': ('-_subject_count', 'room_code', 'pk'),
    'camera_count': ('_camera_count', 'room_code', 'pk'),
    '-camera_count': ('-_camera_count', 'room_code', 'pk'),
}

SUBJECT_ORDERING_MAP = {
    'subject_code': ('subject_code', 'pk'),
    '-subject_code': ('-subject_code', '-pk'),
    'subject_name': ('subject_name', 'subject_code', 'pk'),
    '-subject_name': ('-subject_name', 'subject_code', 'pk'),
    'classroom': ('classroom__room_code', 'subject_code', 'pk'),
    '-classroom': ('-classroom__room_code', 'subject_code', 'pk'),
    'teacher': ('teacher__first_name', 'teacher__last_name', 'teacher__username', 'pk'),
    '-teacher': ('-teacher__first_name', '-teacher__last_name', '-teacher__username', '-pk'),
    'session_count': ('_session_count', 'subject_code', 'pk'),
    '-session_count': ('-_session_count', 'subject_code', 'pk'),
}

CAMERA_ORDERING_MAP = {
    'camera_name': ('camera_name', 'pk'),
    '-camera_name': ('-camera_name', '-pk'),
    'classroom': ('classroom__room_code', 'position', 'pk'),
    '-classroom': ('-classroom__room_code', 'position', 'pk'),
    'position': ('position', 'classroom__room_code', 'pk'),
    '-position': ('-position', 'classroom__room_code', 'pk'),
    'status': ('status', 'classroom__room_code', 'position', 'pk'),
    '-status': ('-status', 'classroom__room_code', 'position', 'pk'),
}


class ClassroomMixin:
    permission_classes = [CanAccessInfrastructure]
    serializer_class = ClassroomSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        classrooms = Classroom.objects.select_related('organization').prefetch_related(
            'cameras',
        ).annotate(
            _subject_count=Count(
                'subjects',
                filter=Q(subjects__archived_at__isnull=True),
                distinct=True,
            ),
            _camera_count=Count(
                'cameras',
                filter=Q(cameras__archived_at__isnull=True),
                distinct=True,
            ),
        )
        user = self.request.user
        if user.role in (User.Role.ORG_ADMIN, User.Role.IT_ADMIN):
            classrooms = classrooms.filter(organization=user.organization)
        elif user.role == User.Role.TEACHER:
            classrooms = classrooms.filter(subjects__teacher=user).distinct()
        if not self.kwargs.get('pk'):
            lifecycle = self.request.query_params.get('lifecycle', 'active')
            classrooms = filter_lifecycle(
                classrooms,
                lifecycle,
            )
            if lifecycle in ('', 'active'):
                classrooms = classrooms.filter(
                    organization__status=Organization.Status.ACTIVE,
                    organization__archived_at__isnull=True,
                )
            readiness = self.request.query_params.get('readiness', '').strip().lower()
            if readiness == 'ready':
                classrooms = classrooms.filter(
                    archived_at__isnull=True, _camera_count__gt=0, _subject_count__gt=0,
                )
            elif readiness == 'camera':
                classrooms = classrooms.filter(
                    archived_at__isnull=True, _camera_count=0, _subject_count__gt=0,
                )
            elif readiness == 'subject':
                classrooms = classrooms.filter(
                    archived_at__isnull=True, _camera_count__gt=0, _subject_count=0,
                )
            elif readiness == 'setup':
                classrooms = classrooms.filter(
                    archived_at__isnull=True, _camera_count=0, _subject_count=0,
                )
            search = self.request.query_params.get('search', '').strip()
            if search:
                classrooms = classrooms.filter(
                    Q(room_code__icontains=search)
                    | Q(building__icontains=search)
                    | Q(organization__organization_name__icontains=search)
                )
            return _apply_ordering(
                classrooms,
                self.request.query_params.get('ordering'),
                CLASSROOM_ORDERING_MAP,
                ('room_code', 'pk'),
            )
        return classrooms.order_by('room_code', 'pk')


class ClassroomListCreateView(ClassroomMixin, generics.ListCreateAPIView):
    def perform_create(self, serializer):
        classroom = serializer.save()
        _log_activity(
            self.request,
            f'Created classroom {classroom.pk} ({classroom.room_code}).',
        )


class ClassroomDetailView(ClassroomMixin, generics.RetrieveUpdateDestroyAPIView):
    def perform_update(self, serializer):
        classroom = serializer.save()
        _log_activity(
            self.request,
            f'Updated classroom {classroom.pk} ({classroom.room_code}).',
        )

    def destroy(self, request, *args, **kwargs):
        classroom = self.get_object()
        if classroom.subjects.filter(
            sessions__isnull=False,
            sessions__ended_at__isnull=True,
        ).exists():
            raise serializers.ValidationError({
                'detail': 'End every active session in this classroom before archiving it.',
            })
        if archive_record(classroom, request.user):
            _log_activity(
                request,
                f'Archived classroom {classroom.pk} ({classroom.room_code}).',
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ClassroomRestoreView(ClassroomMixin, generics.GenericAPIView):
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        classroom = self.get_object()
        if classroom.organization.is_archived or classroom.organization.status != Organization.Status.ACTIVE:
            raise serializers.ValidationError({
                'detail': 'Restore the classroom organization first.',
            })
        Organization.objects.select_for_update().get(pk=classroom.organization_id)
        if classroom.is_archived:
            check_organization_quota(classroom.organization, 'classrooms')
        if restore_record(classroom):
            _log_activity(
                request,
                f'Restored classroom {classroom.pk} ({classroom.room_code}).',
            )
        return Response(self.get_serializer(classroom).data)


class AcademicTermMixin:
    permission_classes = [IsOrganizationAdmin]
    serializer_class = AcademicTermSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return AcademicTerm.objects.filter(organization=self.request.user.organization).order_by('-start_date', 'pk')


class AcademicTermListView(AcademicTermMixin, generics.ListCreateAPIView):
    def perform_create(self, serializer):
        term = serializer.save(organization=self.request.user.organization)
        _log_activity(self.request, f'Created academic term {term.pk} ({term.name}).')


class AcademicTermDetailView(AcademicTermMixin, generics.RetrieveUpdateAPIView):
    @transaction.atomic
    def update(self, request, *args, **kwargs):
        Organization.objects.select_for_update().get(pk=request.user.organization_id)
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        term = serializer.save()
        _log_activity(self.request, f'Updated academic term {term.pk} ({term.name}).')


class SubjectMixin:
    permission_classes = [CanAccessClassManagement]
    serializer_class = SubjectSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        subjects = Subject.objects.select_related(
            'classroom', 'classroom__organization', 'teacher', 'academic_term',
        ).annotate(
            _session_count=Count('sessions', distinct=True),
        ).order_by('subject_code', 'pk')
        user = self.request.user
        if user.role == User.Role.ORG_ADMIN:
            subjects = subjects.filter(classroom__organization=user.organization)
        elif user.role == User.Role.TEACHER:
            subjects = subjects.filter(teacher=user)
        if not self.kwargs.get('pk'):
            lifecycle = self.request.query_params.get('lifecycle', 'active')
            subjects = filter_lifecycle(
                subjects,
                lifecycle,
            )
            if lifecycle in ('', 'active'):
                subjects = subjects.filter(
                    classroom__archived_at__isnull=True,
                    classroom__organization__archived_at__isnull=True,
                    classroom__organization__status=Organization.Status.ACTIVE,
                )
            classroom_id = _parse_positive_int(self.request.query_params.get('classroom'))
            if classroom_id is not None:
                subjects = subjects.filter(classroom_id=classroom_id)
            teacher_id = _parse_positive_int(self.request.query_params.get('teacher'))
            if teacher_id is not None:
                subjects = subjects.filter(teacher_id=teacher_id)
            search = self.request.query_params.get('search', '').strip()
            if search:
                subjects = subjects.filter(
                    Q(subject_code__icontains=search)
                    | Q(subject_name__icontains=search)
                    | Q(section__icontains=search)
                    | Q(classroom__room_code__icontains=search)
                    | Q(classroom__building__icontains=search)
                    | Q(classroom__organization__organization_name__icontains=search)
                    | Q(teacher__username__icontains=search)
                    | Q(teacher__first_name__icontains=search)
                    | Q(teacher__last_name__icontains=search)
                )
            return _apply_ordering(
                subjects,
                self.request.query_params.get('ordering'),
                SUBJECT_ORDERING_MAP,
                ('subject_code', 'pk'),
            )
        return subjects


class SubjectListCreateView(SubjectMixin, generics.ListCreateAPIView):
    def perform_create(self, serializer):
        subject = serializer.save()
        _log_activity(
            self.request,
            f'Created subject {subject.pk} ({subject.subject_code}).',
        )


class SubjectDetailView(SubjectMixin, generics.RetrieveUpdateDestroyAPIView):
    @transaction.atomic
    def update(self, request, *args, **kwargs):
        if request.user.organization_id:
            Organization.objects.select_for_update().get(pk=request.user.organization_id)
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        subject = serializer.save()
        _log_activity(
            self.request,
            f'Updated subject {subject.pk} ({subject.subject_code}).',
        )

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        if request.user.organization_id:
            Organization.objects.select_for_update().get(pk=request.user.organization_id)
        subject = self.get_object()
        if subject.scheduled_dates.filter(starts_at__gt=timezone.now(), cancelled=False).exists():
            raise serializers.ValidationError({'detail': 'Remove or cancel this class’s upcoming dates before archiving it.'})
        if subject.sessions.filter(ended_at__isnull=True).exists():
            raise serializers.ValidationError({
                'detail': 'End the active classroom session before archiving this subject.',
            })
        if archive_record(subject, request.user):
            _log_activity(
                request,
                f'Archived subject {subject.pk} ({subject.subject_code}).',
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class SubjectRestoreView(SubjectMixin, generics.GenericAPIView):
    def post(self, request, *args, **kwargs):
        subject = self.get_object()
        if (
            subject.classroom.is_archived
            or subject.classroom.organization.is_archived
            or subject.classroom.organization.status != Organization.Status.ACTIVE
        ):
            raise serializers.ValidationError({
                'detail': 'Restore the classroom and its organization first.',
            })
        if subject.teacher.status != User.Status.ACTIVE or not subject.teacher.is_active:
            raise serializers.ValidationError({'detail': 'Reactivate the assigned teacher first.'})
        if restore_record(subject):
            _log_activity(
                request,
                f'Restored subject {subject.pk} ({subject.subject_code}).',
            )
        return Response(self.get_serializer(subject).data)


class ClassManagementOptionsView(APIView):
    permission_classes = [CanAccessInfrastructure]

    def get(self, request):
        classrooms = Classroom.objects.filter(
            archived_at__isnull=True,
            organization__archived_at__isnull=True,
            organization__status=Organization.Status.ACTIVE,
        )
        subjects = Subject.objects.filter(
            archived_at__isnull=True,
            classroom__archived_at__isnull=True,
        )
        cameras = Camera.objects.filter(
            archived_at__isnull=True,
            classroom__archived_at__isnull=True,
            classroom__organization__archived_at__isnull=True,
            classroom__organization__status=Organization.Status.ACTIVE,
        )
        if request.user.role == User.Role.ORG_ADMIN:
            classrooms = classrooms.filter(organization=request.user.organization)
            subjects = subjects.filter(classroom__organization=request.user.organization)
            cameras = cameras.filter(classroom__organization=request.user.organization)
        elif request.user.role == User.Role.IT_ADMIN:
            classrooms = classrooms.filter(organization=request.user.organization)
            subjects = subjects.none()
            cameras = cameras.filter(classroom__organization=request.user.organization)
        elif request.user.role == User.Role.TEACHER:
            classrooms = classrooms.filter(subjects__teacher=request.user).distinct()
            subjects = subjects.filter(teacher=request.user)
            cameras = cameras.filter(classroom__subjects__teacher=request.user).distinct()

        return Response({
            'camera_positions': [
                {'value': value, 'label': label}
                for value, label in Camera.Position.choices
            ],
            'camera_statuses': [
                {'value': value, 'label': label}
                for value, label in Camera.Status.choices
            ],
            'summary': {
                'classrooms': classrooms.count(),
                'subjects': subjects.count(),
                'cameras': cameras.count(),
                'capacity': classrooms.aggregate(total=Sum('capacity'))['total'] or 0,
            },
        })


class ClassManagementQuickSetupView(APIView):
    permission_classes = [CanManageInfrastructure]

    @staticmethod
    def _nested_save(serializer_class, data, request, field, index=None):
        serializer = serializer_class(data=data, context={'request': request})
        try:
            serializer.is_valid(raise_exception=True)
        except serializers.ValidationError as error:
            detail = error.detail if index is None else {str(index): error.detail}
            raise serializers.ValidationError({field: detail}) from error
        return serializer.save()

    @transaction.atomic
    def post(self, request):
        input_serializer = ClassManagementQuickSetupSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        setup = input_serializer.validated_data
        if request.user.role == User.Role.IT_ADMIN and setup.get('subject'):
            return Response(
                {'detail': 'IT Administrators can only configure classrooms and cameras in Quick Setup.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if 'classroom_id' in setup:
            classrooms = Classroom.objects.filter(
                archived_at__isnull=True,
                organization__archived_at__isnull=True,
                organization__status=Organization.Status.ACTIVE,
            ).select_related('organization')
            if request.user.role in (User.Role.ORG_ADMIN, User.Role.IT_ADMIN):
                classrooms = classrooms.filter(organization=request.user.organization)
            classroom = classrooms.filter(pk=setup['classroom_id']).first()
            if classroom is None:
                raise serializers.ValidationError({
                    'classroom_id': 'Select a classroom you are permitted to manage.',
                })
            Organization.objects.select_for_update().get(pk=classroom.organization_id)
            check_organization_quota(classroom.organization, 'cameras', additional=len(setup['cameras']))
            created_classroom = False
        else:
            if request.user.organization_id:
                Organization.objects.select_for_update().get(pk=request.user.organization_id)
                check_organization_quota(request.user.organization, 'classrooms', additional=1)
                check_organization_quota(request.user.organization, 'cameras', additional=len(setup['cameras']))
            classroom = self._nested_save(
                ClassroomSerializer,
                setup['classroom'],
                request,
                'classroom',
            )
            created_classroom = True

        cameras = []
        for index, camera_data in enumerate(setup['cameras']):
            cameras.append(self._nested_save(
                CameraSerializer,
                {
                    **camera_data,
                    'classroom': classroom.pk,
                    'status': Camera.Status.ACTIVE,
                },
                request,
                'cameras',
                index,
            ))

        subject = None
        if setup.get('subject'):
            subject = self._nested_save(
                SubjectSerializer,
                {**setup['subject'], 'classroom': classroom.pk},
                request,
                'subject',
            )

        _log_activity(
            request,
            f'Completed quick setup for classroom {classroom.pk} '
            f'({classroom.room_code}): {len(cameras)} camera(s) and '
            f'{1 if subject else 0} subject(s).',
        )
        return Response({
            'classroom': ClassroomSerializer(classroom, context={'request': request}).data,
            'cameras': CameraSerializer(cameras, many=True, context={'request': request}).data,
            'subject': (
                SubjectSerializer(subject, context={'request': request}).data
                if subject else None
            ),
            'created_classroom': created_classroom,
        }, status=status.HTTP_201_CREATED)


class CameraMixin:
    permission_classes = [CanAccessInfrastructure]
    serializer_class = CameraSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        cameras = Camera.objects.select_related(
            'classroom', 'classroom__organization',
        ).order_by('classroom__room_code', 'position')
        user = self.request.user
        if user.role in (User.Role.ORG_ADMIN, User.Role.IT_ADMIN):
            cameras = cameras.filter(classroom__organization=user.organization)
        elif user.role == User.Role.TEACHER:
            cameras = cameras.filter(classroom__subjects__teacher=user).distinct()
        if not self.kwargs.get('pk'):
            lifecycle = self.request.query_params.get('lifecycle', 'active')
            cameras = filter_lifecycle(
                cameras,
                lifecycle,
            )
            if lifecycle in ('', 'active'):
                cameras = cameras.filter(
                    classroom__archived_at__isnull=True,
                    classroom__organization__archived_at__isnull=True,
                    classroom__organization__status=Organization.Status.ACTIVE,
                )
            classroom_id = _parse_positive_int(self.request.query_params.get('classroom'))
            if classroom_id is not None:
                cameras = cameras.filter(classroom_id=classroom_id)
            position = self.request.query_params.get('position', '').strip().lower()
            if position in Camera.Position.values:
                cameras = cameras.filter(position=position)
            camera_status = self.request.query_params.get('status', '').strip().lower()
            if camera_status in Camera.Status.values:
                cameras = cameras.filter(status=camera_status)
            ip_state = self.request.query_params.get('ip_state', '').strip().lower()
            if ip_state == 'missing':
                cameras = cameras.filter(ip_address__isnull=True)
            elif ip_state == 'set':
                cameras = cameras.filter(ip_address__isnull=False)
            search = self.request.query_params.get('search', '').strip()
            if search:
                cameras = cameras.filter(
                    Q(camera_name__icontains=search)
                    | Q(ip_address__icontains=search)
                    | Q(position__icontains=search)
                    | Q(classroom__room_code__icontains=search)
                    | Q(classroom__building__icontains=search)
                )
            return _apply_ordering(
                cameras,
                self.request.query_params.get('ordering'),
                CAMERA_ORDERING_MAP,
                ('classroom__room_code', 'position', 'pk'),
            )
        return cameras


class CameraListCreateView(CameraMixin, generics.ListCreateAPIView):
    def perform_create(self, serializer):
        camera = serializer.save()
        _log_activity(
            self.request,
            f'Created camera {camera.pk} ({camera.camera_name}).',
        )


class CameraDetailView(CameraMixin, generics.RetrieveUpdateDestroyAPIView):
    def perform_update(self, serializer):
        camera = serializer.save()
        _log_activity(
            self.request,
            f'Updated camera {camera.pk} ({camera.camera_name}).',
        )

    def destroy(self, request, *args, **kwargs):
        camera = self.get_object()
        if camera.session_cameras.filter(session__ended_at__isnull=True).exists():
            raise serializers.ValidationError({
                'detail': 'End the active classroom session before archiving this camera.',
            })
        if archive_record(camera, request.user):
            _log_activity(
                request,
                f'Archived camera {camera.pk} ({camera.camera_name}).',
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class CameraRestoreView(CameraMixin, generics.GenericAPIView):
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        camera = self.get_object()
        if (
            camera.classroom.is_archived
            or camera.classroom.organization.is_archived
            or camera.classroom.organization.status != Organization.Status.ACTIVE
        ):
            raise serializers.ValidationError({
                'detail': 'Restore the classroom and its organization first.',
            })
        Organization.objects.select_for_update().get(pk=camera.classroom.organization_id)
        if camera.is_archived:
            check_organization_quota(camera.classroom.organization, 'cameras')
        if restore_record(camera):
            _log_activity(
                request,
                f'Restored camera {camera.pk} ({camera.camera_name}).',
            )
        return Response(self.get_serializer(camera).data)


def _engagement_snapshot(sessions):
    totals = EngagementSummary.objects.filter(event__session__in=sessions).aggregate(
        engaged=Sum('engaged_count'),
        attentive=Sum('attentive_count'),
        confused=Sum('confused_count'),
        bored=Sum('bored_count'),
        disengaged=Sum('disengaged_count'),
        total_detected=Sum('total_detected'),
    )
    distribution_counts = {
        key: totals[key] or 0
        for key in ('engaged', 'attentive', 'confused', 'bored', 'disengaged')
    }
    total_detected = totals['total_detected'] or 0
    classified = sum(distribution_counts.values())
    if not classified:
        return {
            'has_data': False,
            'total_detected': total_detected,
            'average_score': None,
            'distribution': {key: 0 for key in distribution_counts},
        }

    return {
        'has_data': True,
        'total_detected': total_detected,
        'average_score': engaged_percentage(distribution_counts['engaged'], classified),
        'distribution': {
            key: _percentage(count, classified) or 0
            for key, count in distribution_counts.items()
        },
    }


class DashboardSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if user.role == User.Role.SYSTEM_ADMIN:
            organizations = Organization.objects.filter(archived_at__isnull=True)
            active_organizations = organizations.filter(status=Organization.Status.ACTIVE)
            active_org_admins = User.objects.filter(
                role=User.Role.ORG_ADMIN,
                status=User.Status.ACTIVE,
                is_active=True,
                organization__in=active_organizations,
            )
            subs = list(
                OrganizationSubscription.objects.filter(
                    organization__archived_at__isnull=True,
                ).select_related('organization', 'plan')
            )
            statuses = [effective_subscription_status(sub) for sub in subs]
            local_today = timezone.localdate()
            month_start = local_today.replace(day=1)
            collected_month = (
                PaymentRecord.objects.filter(
                    status=PaymentRecord.Status.PAID,
                    organization__archived_at__isnull=True,
                    paid_at__date__gte=month_start,
                ).aggregate(total=Sum('amount_php'))['total']
                or 0
            )
            pending_invoices = PaymentRecord.objects.filter(
                status=PaymentRecord.Status.PENDING,
                organization__archived_at__isnull=True,
            ).count()
            return Response({
                'platform': {
                    'organizations': organizations.count(),
                    'active_organizations': active_organizations.count(),
                    'organization_admins': active_org_admins.count(),
                    'organizations_without_admin': active_organizations.exclude(
                        users__in=active_org_admins,
                    ).count(),
                },
                'billing': {
                    'active_subscriptions': sum(1 for item in statuses if item == 'active'),
                    'trial_subscriptions': sum(1 for item in statuses if item == 'trial'),
                    'past_due_subscriptions': sum(1 for item in statuses if item == 'past_due'),
                    'suspended_subscriptions': sum(1 for item in statuses if item == 'suspended'),
                    'pending_invoices': pending_invoices,
                    'collected_this_month_php': f'{collected_month:.2f}',
                },
            })

        if user.role == User.Role.IT_ADMIN:
            classrooms = Classroom.objects.filter(
                organization=user.organization,
                archived_at__isnull=True,
            )
            cameras = Camera.objects.filter(
                classroom__organization=user.organization,
                archived_at__isnull=True,
                classroom__archived_at__isnull=True,
            )
            stations = list(ScheduleStation.objects.filter(organization=user.organization))
            return Response({
                'it_summary': {
                    'classrooms': classrooms.count(),
                    'rooms_with_cameras': classrooms.filter(cameras__archived_at__isnull=True).distinct().count(),
                    'cameras': cameras.count(),
                    'cameras_with_ip': cameras.filter(ip_address__isnull=False).count(),
                    'edge_stations': len(stations),
                    'edge_stations_online': sum(
                        1 for station in stations if station.is_active and station_is_online(station)
                    ),
                },
            })

        if user.role == User.Role.ORG_ADMIN:
            classrooms = Classroom.objects.filter(
                organization=user.organization,
                archived_at__isnull=True,
            )
            subjects = Subject.objects.filter(
                classroom__organization=user.organization,
                archived_at__isnull=True,
                classroom__archived_at__isnull=True,
            )
            cameras = Camera.objects.filter(
                classroom__organization=user.organization,
                archived_at__isnull=True,
                classroom__archived_at__isnull=True,
            )
        else:
            subjects = Subject.objects.filter(teacher=user, archived_at__isnull=True)
            classrooms = Classroom.objects.filter(
                subjects__teacher=user,
                archived_at__isnull=True,
                subjects__archived_at__isnull=True,
            ).distinct()
            cameras = Camera.objects.filter(
                classroom__subjects__teacher=user,
                archived_at__isnull=True,
                classroom__archived_at__isnull=True,
                classroom__subjects__archived_at__isnull=True,
            ).distinct()
        sessions = sessions_for_user(user).filter(archived_at__isnull=True, started_at__isnull=False)

        today = timezone.localdate()
        today_sessions = sessions.filter(session_date=today)
        recent_sessions = sessions.select_related(
            'subject', 'subject__classroom', 'lesson',
        ).order_by('-started_at')[:5]
        recent_data = []
        for session in recent_sessions:
            engagement = _engagement_snapshot(
                ClassroomSession.objects.filter(pk=session.pk),
            )
            duration = None
            if session.ended_at:
                duration = round((session.ended_at - session.started_at).total_seconds() / 60)
            recent_data.append({
                **meeting_context(session),
                'id': session.pk,
                'subject_name': session.subject.subject_name,
                'subject_code': session.subject.subject_code,
                'classroom': session.subject.classroom.room_code,
                'date': session.session_date.isoformat(),
                'started_at': session.started_at.isoformat(),
                'duration_minutes': duration,
                'average_engagement': engagement['average_score'],
                'status': 'completed' if session.ended_at else 'ongoing',
            })

        payload = {
            'counts': {
                'classrooms': classrooms.count(),
                'subjects': subjects.count(),
                'cameras': cameras.count(),
                'sessions_today': today_sessions.count(),
            },
            'recent_sessions': recent_data,
            'engagement': _engagement_snapshot(today_sessions),
            'alerts_today': EngagementAlert.objects.filter(
                summary__event__session__in=today_sessions,
                created_at__date=today,
            ).count(),
        }
        if user.role == User.Role.TEACHER:
            now = timezone.now()
            todays_classes = list(
                ScheduledOccurrence.objects.filter(
                    subject__teacher=user,
                    subject__archived_at__isnull=True,
                    subject__classroom__archived_at__isnull=True,
                    subject__academic_term__status=AcademicTerm.Status.ACTIVE,
                    cancelled=False,
                    local_date=today,
                )
                .select_related('subject', 'subject__classroom')
                .order_by('starts_at', 'pk')
            )
            upcoming = next((row for row in todays_classes if row.ends_at > now), None)
            payload['teacher_summary'] = {
                'classes_today': len(todays_classes),
                'next_class': (
                    {
                        'id': upcoming.pk,
                        'subject_code': upcoming.subject.subject_code,
                        'subject_name': upcoming.subject.subject_name,
                        'room_code': upcoming.subject.classroom.room_code,
                        'starts_at': upcoming.starts_at.isoformat(),
                        'ends_at': upcoming.ends_at.isoformat(),
                    }
                    if upcoming else None
                ),
                'saved_lessons': LessonProgress.objects.filter(
                    owner=user,
                    state=LessonProgress.State.SAVED,
                ).count(),
            }
        return Response(payload)
