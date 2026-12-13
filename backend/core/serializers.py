from contextlib import contextmanager
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from .billing import check_organization_quota, organization_subscription_state
from .models import AcademicTerm, Camera, Classroom, Organization, Subject, SystemLog
from .system_logs import classify_log_activity
from .validation import normalize_business_code, normalize_contact_number


User = get_user_model()


class LoginSerializer(serializers.Serializer):
    identity = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetTokenSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()


class PasswordResetConfirmSerializer(PasswordResetTokenSerializer):
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirmation = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        errors = {}
        if attrs['new_password'] != attrs['password_confirmation']:
            errors['password_confirmation'] = 'The passwords do not match.'
        try:
            validate_password(attrs['new_password'], user=self.context['user'])
        except DjangoValidationError as error:
            errors['new_password'] = list(error.messages)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class UserSerializer(serializers.ModelSerializer):
    can_access_admin = serializers.SerializerMethodField()
    subscription_status = serializers.SerializerMethodField()
    subscription_locked = serializers.SerializerMethodField()
    in_grace_period = serializers.SerializerMethodField()
    grace_days_remaining = serializers.SerializerMethodField()
    subscription_reason = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'middle_name',
            'last_name',
            'contact_no',
            'role',
            'status',
            'organization',
            'can_access_admin',
            'subscription_status',
            'subscription_locked',
            'in_grace_period',
            'grace_days_remaining',
            'subscription_reason',
        )
        read_only_fields = fields

    def _subscription_state(self, user):
        cache = getattr(self, '_subscription_state_cache', None)
        if cache is None:
            cache = {}
            self._subscription_state_cache = cache
        key = (user.pk, user.organization_id, user.role)
        if key not in cache:
            if user.role == User.Role.SYSTEM_ADMIN or not user.organization_id:
                cache[key] = organization_subscription_state(None)
            else:
                cache[key] = organization_subscription_state(user.organization)
        return cache[key]

    def get_can_access_admin(self, user):
        return bool(
            user.is_active
            and user.is_staff
            and user.status == User.Status.ACTIVE
        )

    def get_subscription_status(self, user):
        return self._subscription_state(user)['status']

    def get_subscription_locked(self, user):
        return self._subscription_state(user)['locked']

    def get_in_grace_period(self, user):
        return self._subscription_state(user)['in_grace_period']

    def get_grace_days_remaining(self, user):
        return self._subscription_state(user)['grace_days_remaining']

    def get_subscription_reason(self, user):
        return self._subscription_state(user)['reason']


class SettingsUserSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source='get_role_display', read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = User
        fields = (
            'id', 'username', 'email', 'first_name', 'middle_name', 'last_name',
            'contact_no', 'role', 'role_label', 'status', 'status_label',
            'organization', 'date_joined',
        )
        read_only_fields = fields


class SettingsOrganizationSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Organization
        fields = (
            'id', 'organization_name', 'organization_code', 'address',
            'contact_email', 'contact_no', 'status', 'status_label', 'created_at',
        )
        read_only_fields = fields


class ManagedOrganizationSerializer(serializers.ModelSerializer):
    is_archived = serializers.BooleanField(read_only=True)
    contact_email = serializers.EmailField(required=False, allow_blank=True)
    contact_no = serializers.CharField(required=False, allow_blank=True, max_length=20)

    class Meta:
        model = Organization
        fields = (
            'id', 'organization_name', 'organization_code', 'address',
            'contact_email', 'contact_no', 'status', 'created_at',
            'archived_at', 'is_archived',
        )
        read_only_fields = (
            'id', 'status', 'created_at', 'archived_at', 'is_archived',
        )

    def validate_organization_code(self, value):
        value = normalize_business_code(value)
        organizations = Organization.objects.filter(organization_code__iexact=value)
        if self.instance:
            organizations = organizations.exclude(pk=self.instance.pk)
        if organizations.exists():
            raise serializers.ValidationError(
                'An organization with this code already exists.',
            )
        return value

    def validate_contact_email(self, value):
        return value.strip().lower()

    def validate_contact_no(self, value):
        return normalize_contact_number(value)


class ProfileSettingsSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=False)
    contact_no = serializers.CharField(required=False, allow_blank=True, max_length=20)

    class Meta:
        model = User
        fields = ('first_name', 'middle_name', 'last_name', 'email', 'contact_no')
        extra_kwargs = {
            'first_name': {'allow_blank': False},
            'last_name': {'allow_blank': False},
        }

    def validate_email(self, value):
        value = value.strip().lower()
        matches = User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk)
        if matches.exists():
            raise serializers.ValidationError('A user with this email address already exists.')
        return value

    def validate_contact_no(self, value):
        return normalize_contact_number(value)


class OrganizationSettingsSerializer(serializers.ModelSerializer):
    contact_email = serializers.EmailField(required=False, allow_blank=True)
    contact_no = serializers.CharField(required=False, allow_blank=True, max_length=20)

    class Meta:
        model = Organization
        fields = ('address', 'contact_email', 'contact_no')

    def validate_contact_email(self, value):
        return value.strip().lower()

    def validate_contact_no(self, value):
        return normalize_contact_number(value)


class PasswordSettingsSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirmation = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = self.context['request'].user
        errors = {}
        if not user.check_password(attrs['current_password']):
            errors['current_password'] = 'The current password is incorrect.'
        if attrs['new_password'] != attrs['password_confirmation']:
            errors['password_confirmation'] = 'The passwords do not match.'
        try:
            validate_password(attrs['new_password'], user=user)
        except DjangoValidationError as error:
            errors['new_password'] = list(error.messages)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def save(self):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user


class RegistrationSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    first_name = serializers.CharField(required=True)
    last_name = serializers.CharField(required=True)
    organization_code = serializers.CharField(write_only=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirmation = serializers.CharField(write_only=True, trim_whitespace=False)
    contact_no = serializers.CharField(required=False, allow_blank=True, max_length=20)

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'middle_name',
            'last_name',
            'contact_no',
            'organization_code',
            'password',
            'password_confirmation',
        )
        read_only_fields = ('id',)

    def validate_username(self, value):
        value = value.strip()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError('A user with this username already exists.')
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('A user with this email address already exists.')
        return value

    def validate_contact_no(self, value):
        return normalize_contact_number(value)

    def validate_organization_code(self, value):
        value = normalize_business_code(value)
        try:
            return Organization.objects.get(
                organization_code__iexact=value,
                status=Organization.Status.ACTIVE,
                archived_at__isnull=True,
            )
        except Organization.DoesNotExist:
            raise serializers.ValidationError('Enter a valid active organization code.')

    def validate(self, attrs):
        password = attrs.get('password')
        if password != attrs.get('password_confirmation'):
            raise serializers.ValidationError({
                'password_confirmation': 'The passwords do not match.',
            })

        candidate = User(
            username=attrs.get('username'),
            email=attrs.get('email'),
            first_name=attrs.get('first_name'),
            middle_name=attrs.get('middle_name', ''),
            last_name=attrs.get('last_name'),
            contact_no=attrs.get('contact_no', ''),
            organization=attrs.get('organization_code'),
        )
        try:
            validate_password(password, user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({'password': list(error.messages)})

        check_organization_quota(attrs.get('organization_code'), 'teachers')
        return attrs

    def create(self, validated_data):
        organization = validated_data.pop('organization_code')
        validated_data.pop('password_confirmation')
        password = validated_data.pop('password')
        return User.objects.create_user(
            **validated_data,
            organization=organization,
            password=password,
            role=User.Role.TEACHER,
            status=User.Status.ACTIVE,
        )


class ManagedUserSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(
        source='organization.organization_name',
        read_only=True,
        default=None,
    )

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'middle_name',
            'last_name',
            'contact_no',
            'role',
            'status',
            'organization',
            'organization_name',
            'date_joined',
        )
        read_only_fields = fields


class ManagedUserWriteSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(
        source='organization.organization_name',
        read_only=True,
        default=None,
    )
    email = serializers.EmailField(required=True)
    first_name = serializers.CharField(required=True)
    last_name = serializers.CharField(required=True)
    organization = serializers.PrimaryKeyRelatedField(
        queryset=Organization.objects.all(),
        allow_null=True,
        required=False,
    )
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        required=False,
    )
    contact_no = serializers.CharField(required=False, allow_blank=True, max_length=20)

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'middle_name',
            'last_name',
            'contact_no',
            'role',
            'status',
            'organization',
            'organization_name',
            'date_joined',
            'password',
        )
        read_only_fields = ('id', 'organization_name', 'date_joined')

    def validate_username(self, value):
        value = value.strip()
        users = User.objects.filter(username__iexact=value)
        if self.instance:
            users = users.exclude(pk=self.instance.pk)
        if users.exists():
            raise serializers.ValidationError('A user with this username already exists.')
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        users = User.objects.filter(email__iexact=value)
        if self.instance:
            users = users.exclude(pk=self.instance.pk)
        if users.exists():
            raise serializers.ValidationError('A user with this email address already exists.')
        return value

    def validate_contact_no(self, value):
        return normalize_contact_number(value)

    def validate(self, attrs):
        request_user = self.context['request'].user
        current_role = self.instance.role if self.instance else User.Role.TEACHER
        current_status = self.instance.status if self.instance else User.Status.ACTIVE
        current_organization = self.instance.organization if self.instance else None
        role = attrs.get('role', current_role)
        status_value = attrs.get('status', current_status)
        organization = attrs.get('organization', current_organization)
        errors = {}

        if self.instance == request_user:
            if 'role' in attrs and role != current_role:
                errors['role'] = 'You cannot change your own role.'
            if 'status' in attrs and status_value != current_status:
                errors['status'] = 'You cannot change your own account status.'
            if 'organization' in attrs and organization != current_organization:
                errors['organization'] = 'You cannot change your own organization.'

        deactivating_last_system_admin = bool(
            self.instance
            and self.instance.role == User.Role.SYSTEM_ADMIN
            and self.instance.status == User.Status.ACTIVE
            and (
                status_value == User.Status.INACTIVE
                or role != User.Role.SYSTEM_ADMIN
            )
            and not User.objects.filter(
                role=User.Role.SYSTEM_ADMIN,
                status=User.Status.ACTIVE,
                is_active=True,
            ).exclude(pk=self.instance.pk).exists()
        )
        if deactivating_last_system_admin:
            errors['status'] = 'At least one active System Administrator is required.'
        if (
            self.instance
            and status_value == User.Status.INACTIVE
            and current_status == User.Status.ACTIVE
            and self.instance.sessions.filter(ended_at__isnull=True).exists()
        ):
            errors['status'] = 'End this user’s active classroom session before deactivating the account.'

        if request_user.role == User.Role.ORG_ADMIN:
            allowed_org_roles = (User.Role.TEACHER, User.Role.IT_ADMIN)
            if 'role' in attrs and role not in allowed_org_roles:
                errors['role'] = 'Organization Administrators can only manage Teachers and IT Administrators.'
            if 'organization' in attrs and organization != request_user.organization:
                errors['organization'] = 'You can only assign users to your organization.'
            if 'role' not in attrs and self.instance is None:
                role = User.Role.TEACHER
                attrs['role'] = role
            elif role not in allowed_org_roles:
                role = User.Role.TEACHER
                attrs['role'] = role
            attrs['organization'] = request_user.organization
            organization = request_user.organization

        if request_user.role == User.Role.SYSTEM_ADMIN and role != User.Role.ORG_ADMIN:
            errors['role'] = 'Platform Administrators can only manage Organization Administrators here.'

        if role == User.Role.SYSTEM_ADMIN:
            if organization is not None:
                errors['organization'] = 'System Administrators are not assigned to an organization.'
            attrs['organization'] = None
        elif organization is None:
            errors['organization'] = 'An organization is required for this role.'
        elif organization.status != Organization.Status.ACTIVE:
            errors['organization'] = 'Select an active organization.'

        password = attrs.get('password')
        if self.instance is None and not password:
            errors['password'] = 'A password is required.'
        elif password:
            candidate = self.instance or User()
            for field in ('username', 'email', 'first_name', 'last_name'):
                if field in attrs:
                    setattr(candidate, field, attrs[field])
            try:
                validate_password(password, user=candidate)
            except DjangoValidationError as error:
                errors['password'] = list(error.messages)

        if errors:
            raise serializers.ValidationError(errors)

        if role == User.Role.TEACHER and status_value == User.Status.ACTIVE and organization is not None:
            activating_teacher = (
                self.instance is None
                or current_status != User.Status.ACTIVE
                or current_role != User.Role.TEACHER
                or current_organization != organization
            )
            if activating_teacher:
                check_organization_quota(organization, 'teachers')

        return attrs

    @staticmethod
    def _sync_access_flags(user):
        user.is_active = user.status == User.Status.ACTIVE
        user.is_staff = user.role == User.Role.SYSTEM_ADMIN
        user.is_superuser = user.role == User.Role.SYSTEM_ADMIN

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User.objects.create_user(password=password, **validated_data)
        self._sync_access_flags(user)
        user.save(update_fields=['is_active', 'is_staff', 'is_superuser'])
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        self._sync_access_flags(instance)
        instance.save()
        return instance


class ClassroomSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(
        source='organization.organization_name',
        read_only=True,
    )
    subject_count = serializers.SerializerMethodField()
    camera_count = serializers.SerializerMethodField()
    camera_positions = serializers.SerializerMethodField()
    capacity = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
        max_value=10000,
    )
    is_archived = serializers.BooleanField(read_only=True)

    class Meta:
        model = Classroom
        fields = (
            'id',
            'organization',
            'organization_name',
            'room_code',
            'building',
            'capacity',
            'subject_count',
            'camera_count',
            'camera_positions',
            'archived_at',
            'is_archived',
        )
        read_only_fields = (
            'id', 'organization_name', 'subject_count', 'camera_count', 'camera_positions',
            'archived_at', 'is_archived',
        )

    def get_subject_count(self, classroom):
        annotated_count = getattr(classroom, '_subject_count', None)
        return (
            annotated_count
            if annotated_count is not None
            else classroom.subjects.filter(archived_at__isnull=True).count()
        )

    def get_camera_count(self, classroom):
        annotated_count = getattr(classroom, '_camera_count', None)
        return (
            annotated_count
            if annotated_count is not None
            else classroom.cameras.filter(archived_at__isnull=True).count()
        )

    def get_camera_positions(self, classroom):
        return [
            camera.position
            for camera in classroom.cameras.all()
            if not camera.is_archived
        ]

    def validate_room_code(self, value):
        return normalize_business_code(value)

    def validate(self, attrs):
        request_user = self.context['request'].user
        organization = attrs.get(
            'organization',
            self.instance.organization if self.instance else None,
        )
        if request_user.role in (User.Role.ORG_ADMIN, User.Role.IT_ADMIN):
            if organization and organization != request_user.organization:
                raise serializers.ValidationError({
                    'organization': 'You can only manage classrooms in your organization.',
                })
            attrs['organization'] = request_user.organization
            organization = request_user.organization
        if organization is None:
            raise serializers.ValidationError({'organization': 'An organization is required.'})
        if organization.status != Organization.Status.ACTIVE or organization.is_archived:
            raise serializers.ValidationError({'organization': 'Select an active organization.'})
        if self.instance and self.instance.is_archived:
            raise serializers.ValidationError({'detail': 'Restore this classroom before editing it.'})
        if (
            self.instance
            and organization != self.instance.organization
            and (self.instance.subjects.exists() or self.instance.cameras.exists())
        ):
            raise serializers.ValidationError({
                'organization': 'A classroom with subjects or cameras cannot be moved to another organization.',
            })
        room_code = attrs.get(
            'room_code',
            self.instance.room_code if self.instance else '',
        )
        classrooms = Classroom.objects.filter(
            organization=organization,
            room_code__iexact=room_code,
        )
        if self.instance:
            classrooms = classrooms.exclude(pk=self.instance.pk)
        if classrooms.exists():
            raise serializers.ValidationError(self.duplicate_error)
        if self.instance is None:
            check_organization_quota(organization, 'classrooms')
        return attrs

    duplicate_error = {'room_code': 'A classroom with this room code already exists in this organization.'}

    def save(self, **kwargs):
        with scheduling_write({'classrooms_org_room_code_ci_unique': self.duplicate_error}):
            return super().save(**kwargs)


@contextmanager
def scheduling_write(errors):
    try:
        with transaction.atomic():
            yield
    except IntegrityError as error:
        for constraint, fields in errors.items():
            if constraint in str(error):
                raise serializers.ValidationError(fields) from error
        raise


class AcademicTermSerializer(serializers.ModelSerializer):
    duplicate_error = {'name': 'A term with this name already exists for this academic year.'}
    has_ended = serializers.SerializerMethodField()

    class Meta:
        model = AcademicTerm
        fields = ('id', 'academic_year', 'name', 'start_date', 'end_date', 'timezone', 'status', 'has_ended')
        read_only_fields = ('status',)

    def get_has_ended(self, term):
        return timezone.now().astimezone(ZoneInfo(term.timezone)).date() > term.end_date

    def validate_timezone(self, value):
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise serializers.ValidationError('Choose a valid timezone, such as Asia/Manila.')
        return value

    def validate(self, attrs):
        current = self.instance
        if current and current.status != AcademicTerm.Status.DRAFT:
            raise serializers.ValidationError('Only draft terms can be edited here.')
        start = attrs['start_date'] if 'start_date' in attrs else current.start_date
        end = attrs['end_date'] if 'end_date' in attrs else current.end_date
        if end < start:
            raise serializers.ValidationError({'end_date': 'Use an end date on or after the start date.'})
        terms = AcademicTerm.objects.filter(
            organization=self.context['request'].user.organization,
            academic_year__iexact=attrs['academic_year'] if 'academic_year' in attrs else current.academic_year,
            name__iexact=attrs['name'] if 'name' in attrs else current.name,
        )
        if current:
            terms = terms.exclude(pk=current.pk)
        if terms.exists():
            raise serializers.ValidationError(self.duplicate_error)
        return attrs

    def save(self, **kwargs):
        with scheduling_write({'terms_org_year_name_unique': self.duplicate_error}):
            return super().save(**kwargs)


class SubjectSerializer(serializers.ModelSerializer):
    classroom_room_code = serializers.CharField(source='classroom.room_code', read_only=True)
    building = serializers.CharField(source='classroom.building', read_only=True)
    capacity = serializers.IntegerField(source='classroom.capacity', read_only=True)
    organization = serializers.IntegerField(source='classroom.organization_id', read_only=True)
    organization_name = serializers.CharField(
        source='classroom.organization.organization_name',
        read_only=True,
    )
    teacher_name = serializers.SerializerMethodField()
    session_count = serializers.SerializerMethodField()
    is_archived = serializers.BooleanField(read_only=True)
    academic_term_name = serializers.CharField(source='academic_term.name', read_only=True, default=None)

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        fields['academic_term'].queryset = AcademicTerm.objects.filter(
            organization_id=getattr(getattr(request, 'user', None), 'organization_id', None),
        )
        return fields

    class Meta:
        model = Subject
        fields = (
            'id',
            'subject_code',
            'subject_name',
            'academic_term',
            'academic_term_name',
            'section',
            'classroom',
            'classroom_room_code',
            'building',
            'capacity',
            'organization',
            'organization_name',
            'teacher',
            'teacher_name',
            'session_count',
            'archived_at',
            'is_archived',
        )
        read_only_fields = (
            'id',
            'classroom_room_code',
            'building',
            'capacity',
            'organization',
            'organization_name',
            'teacher_name',
            'session_count',
            'archived_at',
            'is_archived',
        )

    def get_teacher_name(self, subject):
        return subject.teacher.get_full_name() or subject.teacher.username

    def get_session_count(self, subject):
        annotated_count = getattr(subject, '_session_count', None)
        return annotated_count if annotated_count is not None else subject.sessions.count()

    def validate_subject_code(self, value):
        return normalize_business_code(value)

    def validate(self, attrs):
        request_user = self.context['request'].user
        classroom = attrs.get(
            'classroom',
            self.instance.classroom if self.instance else None,
        )
        teacher = attrs.get(
            'teacher',
            self.instance.teacher if self.instance else None,
        )
        errors = {}

        if classroom is None:
            errors['classroom'] = 'A classroom is required.'
        elif (
            classroom.is_archived
            or classroom.organization.is_archived
            or classroom.organization.status != Organization.Status.ACTIVE
        ):
            errors['classroom'] = 'Select a classroom from an active organization.'
        elif (
            request_user.role == User.Role.ORG_ADMIN
            and classroom.organization_id != request_user.organization_id
        ):
            errors['classroom'] = 'You can only manage subjects in your organization.'

        if teacher is None:
            errors['teacher'] = 'A teacher is required.'
        elif teacher.role != User.Role.TEACHER:
            errors['teacher'] = 'The assigned user must have the Teacher role.'
        elif teacher.status != User.Status.ACTIVE or not teacher.is_active:
            errors['teacher'] = 'Select an active teacher.'
        elif classroom and teacher.organization_id != classroom.organization_id:
            errors['teacher'] = 'The teacher must belong to the classroom organization.'

        if self.instance and self.instance.is_archived:
            errors['detail'] = 'Restore this subject before editing it.'

        current = self.instance
        term = attrs.get('academic_term', current.academic_term if current else None)
        section = attrs.get('section', current.section if current else '')
        code = attrs.get('subject_code', current.subject_code if current else '')
        if term:
            if classroom and term.organization_id != classroom.organization_id:
                errors['academic_term'] = 'Select an academic term in the classroom organization.'
            elif term.status == AcademicTerm.Status.CLOSED and (not current or current.academic_term_id != term.pk):
                errors['academic_term'] = 'Select an academic term that is open.'
            if not section.strip():
                errors['section'] = 'Enter the section for this class.'

        if current:
            if term and not current.academic_term_id:
                errors['academic_term'] = 'Create a new class for this term to preserve the original class record.'
            elif current.academic_term_id and not term:
                errors['academic_term'] = 'A class with an academic term cannot become unscheduled.'
        if current and current.academic_term_id:
            if term and term.pk != current.academic_term_id and current.weekly_slots.exists():
                errors['academic_term'] = 'Remove this class’s weekly slots before changing its term.'
            changed = (
                (term.pk if term else None) != current.academic_term_id
                or section != current.section or code != current.subject_code
                or classroom != current.classroom or teacher != current.teacher
            )
            if changed and (
                current.academic_term.status == AcademicTerm.Status.CLOSED
                or current.weekly_slots.filter(dirty=False).exists()
                or current.scheduled_dates.exists()
                or current.sessions.exists()
            ):
                errors['detail'] = 'Create a new class to change the assignment of a published class or a class with session history.'

        if errors:
            raise serializers.ValidationError(errors)

        subjects = Subject.objects.filter(academic_term=term, subject_code__iexact=code)
        if current:
            subjects = subjects.exclude(pk=current.pk)
        if term:
            subjects = subjects.filter(section__iexact=section)
        else:
            subjects = subjects.filter(classroom__organization_id=classroom.organization_id)
        if subjects.exists():
            raise serializers.ValidationError(self.duplicate_errors(term))
        return attrs

    @staticmethod
    def duplicate_errors(term):
        if term:
            return {'section': 'This subject code and section already exist in the selected term.'}
        return {'subject_code': 'A subject with this subject code already exists in this organization.'}

    def save(self, **kwargs):
        with scheduling_write({
            'subjects_classroom_legacy_code_unique': self.duplicate_errors(False),
            'subjects_term_code_section_unique': self.duplicate_errors(True),
        }):
            classroom = self.validated_data.get(
                'classroom',
                self.instance.classroom if self.instance else None,
            )
            term = self.validated_data.get(
                'academic_term',
                self.instance.academic_term if self.instance else None,
            )
            if term is None and classroom is not None:
                Organization.objects.select_for_update().get(pk=classroom.organization_id)
                code = self.validated_data.get(
                    'subject_code',
                    self.instance.subject_code if self.instance else '',
                )
                duplicates = Subject.objects.filter(
                    academic_term__isnull=True,
                    classroom__organization_id=classroom.organization_id,
                    subject_code__iexact=code,
                )
                if self.instance:
                    duplicates = duplicates.exclude(pk=self.instance.pk)
                if duplicates.exists():
                    raise serializers.ValidationError(self.duplicate_errors(False))
            return super().save(**kwargs)


class CameraSerializer(serializers.ModelSerializer):
    ip_address = serializers.IPAddressField(
        protocol='IPv4',
        required=False,
        allow_null=True,
    )
    classroom_room_code = serializers.CharField(source='classroom.room_code', read_only=True)
    organization = serializers.IntegerField(source='classroom.organization_id', read_only=True)
    organization_name = serializers.CharField(
        source='classroom.organization.organization_name',
        read_only=True,
    )
    position_label = serializers.CharField(source='get_position_display', read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)
    is_archived = serializers.BooleanField(read_only=True)

    class Meta:
        model = Camera
        fields = (
            'id',
            'classroom',
            'classroom_room_code',
            'organization',
            'organization_name',
            'camera_name',
            'ip_address',
            'position',
            'position_label',
            'status',
            'status_label',
            'archived_at',
            'is_archived',
        )
        read_only_fields = (
            'id',
            'classroom_room_code',
            'organization',
            'organization_name',
            'position_label',
            'status_label',
            'archived_at',
            'is_archived',
        )
        validators = []

    def validate_camera_name(self, value):
        return value.strip()

    def validate(self, attrs):
        request_user = self.context['request'].user
        classroom = attrs.get(
            'classroom',
            self.instance.classroom if self.instance else None,
        )
        camera_name = attrs.get(
            'camera_name',
            self.instance.camera_name if self.instance else '',
        )
        position = attrs.get(
            'position',
            self.instance.position if self.instance else None,
        )
        ip_address = attrs.get(
            'ip_address',
            self.instance.ip_address if self.instance else None,
        )
        errors = {}

        if classroom is None:
            errors['classroom'] = 'A classroom is required.'
        elif (
            classroom.is_archived
            or classroom.organization.is_archived
            or classroom.organization.status != Organization.Status.ACTIVE
        ):
            errors['classroom'] = 'Select a classroom from an active organization.'
        elif (
            request_user.role in (User.Role.ORG_ADMIN, User.Role.IT_ADMIN)
            and classroom.organization_id != request_user.organization_id
        ):
            errors['classroom'] = 'You can only manage cameras in your organization.'

        if classroom:
            matching_names = Camera.objects.filter(
                classroom=classroom,
                camera_name__iexact=camera_name,
            )
            matching_positions = Camera.objects.filter(
                classroom=classroom,
                position=position,
            )
            if self.instance:
                matching_names = matching_names.exclude(pk=self.instance.pk)
                matching_positions = matching_positions.exclude(pk=self.instance.pk)
            if matching_names.exists():
                errors['camera_name'] = 'A camera with this name already exists in the classroom.'
            if matching_positions.exists():
                errors['position'] = 'This camera position is already configured for the classroom.'
            if ip_address:
                matching_ips = Camera.objects.filter(
                    classroom__organization=classroom.organization,
                    ip_address=ip_address,
                )
                if self.instance:
                    matching_ips = matching_ips.exclude(pk=self.instance.pk)
                if matching_ips.exists():
                    errors['ip_address'] = 'A camera with this IP address already exists in the organization.'

        if self.instance and self.instance.is_archived:
            errors['detail'] = 'Restore this camera before editing it.'

        if errors:
            raise serializers.ValidationError(errors)
        if self.instance is None and classroom is not None:
            check_organization_quota(classroom.organization, 'cameras')
        return attrs


class QuickSetupClassroomInputSerializer(serializers.Serializer):
    organization = serializers.IntegerField(min_value=1)
    room_code = serializers.CharField(max_length=30)
    building = serializers.CharField(max_length=100, required=False, allow_blank=True)
    capacity = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
        max_value=10000,
    )


class QuickSetupCameraInputSerializer(serializers.Serializer):
    camera_name = serializers.CharField(max_length=50)
    ip_address = serializers.IPAddressField(protocol='IPv4', required=False, allow_null=True)
    position = serializers.ChoiceField(choices=Camera.Position.choices)


class QuickSetupSubjectInputSerializer(serializers.Serializer):
    subject_code = serializers.CharField(max_length=30)
    subject_name = serializers.CharField(max_length=150)
    teacher = serializers.IntegerField(min_value=1)


class ClassManagementQuickSetupSerializer(serializers.Serializer):
    classroom_id = serializers.IntegerField(required=False, min_value=1)
    classroom = QuickSetupClassroomInputSerializer(required=False)
    cameras = QuickSetupCameraInputSerializer(many=True, allow_empty=False)
    subject = QuickSetupSubjectInputSerializer(required=False, allow_null=True)

    def validate(self, attrs):
        has_existing = 'classroom_id' in attrs
        has_new = 'classroom' in attrs
        if has_existing == has_new:
            raise serializers.ValidationError(
                'Choose one existing classroom or provide one new classroom.',
            )

        positions = [camera['position'] for camera in attrs['cameras']]
        names = [camera['camera_name'].strip().lower() for camera in attrs['cameras']]
        errors = {}
        if len(positions) != len(set(positions)):
            errors['cameras'] = 'Each camera position can only be selected once.'
        elif len(names) != len(set(names)):
            errors['cameras'] = 'Camera names must be unique within the classroom.'
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class SystemLogSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    username = serializers.CharField(source='user.username', read_only=True)
    organization_name = serializers.CharField(
        source='user.organization.organization_name',
        read_only=True,
        default='',
    )
    category = serializers.SerializerMethodField()

    class Meta:
        model = SystemLog
        fields = (
            'id',
            'user',
            'user_name',
            'username',
            'organization_name',
            'category',
            'activity',
            'ip_address',
            'logged_at',
        )
        read_only_fields = fields

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_category(self, obj):
        return classify_log_activity(obj.activity)
