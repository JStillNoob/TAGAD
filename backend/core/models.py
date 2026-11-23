from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower, Trim
from django.utils import timezone

from .validation import validate_business_code_format, validate_contact_number_format


def presentation_upload_path(instance, filename):
    extension = Path(filename).suffix.lower()
    return f'presentations/{instance.user_id}/originals/{uuid4().hex}{extension}'


def presentation_preview_path(instance, filename):
    return f'presentations/{instance.user_id}/previews/{uuid4().hex}.pdf'


def presentation_slide_path(instance, filename):
    return (
        f'presentations/{instance.presentation.user_id}/slides/'
        f'{instance.presentation_id}/{uuid4().hex}.png'
    )


class ArchiveableModel(models.Model):
    archived_at = models.DateTimeField(null=True, blank=True, db_index=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
    )

    class Meta:
        abstract = True

    @property
    def is_archived(self):
        return self.archived_at is not None


class Organization(ArchiveableModel):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    organization_name = models.CharField(max_length=150)
    organization_code = models.CharField(
        max_length=20,
        unique=True,
        validators=[validate_business_code_format],
    )
    address = models.CharField(max_length=255, blank=True)
    contact_email = models.EmailField(max_length=100, blank=True)
    contact_no = models.CharField(
        max_length=20,
        blank=True,
        validators=[validate_contact_number_format],
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'organizations'
        constraints = [
            models.UniqueConstraint(
                Lower('organization_code'),
                name='organizations_code_ci_unique',
            ),
        ]

    def save(self, *args, **kwargs):
        update_fields = kwargs.get('update_fields')
        if self._state.adding or update_fields is None or 'organization_code' in update_fields:
            self.organization_code = self.organization_code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.organization_name


class User(AbstractUser):
    class Role(models.TextChoices):
        SYSTEM_ADMIN = 'system_admin', 'System Administrator'
        ORG_ADMIN = 'org_admin', 'Organization Administrator'
        TEACHER = 'teacher', 'Teacher'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name='users',
        null=True, blank=True,
    )
    middle_name = models.CharField(max_length=50, blank=True)
    contact_no = models.CharField(
        max_length=20,
        blank=True,
        validators=[validate_contact_number_format],
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.TEACHER)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        db_table = 'users'
        constraints = [
            models.UniqueConstraint(
                Lower('username'),
                name='users_username_ci_unique',
            ),
            models.UniqueConstraint(
                Lower('email'),
                condition=~Q(email=''),
                name='users_email_ci_unique',
            ),
        ]


class Classroom(ArchiveableModel):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='classrooms')
    room_code = models.CharField(
        max_length=30,
        unique=True,
        validators=[validate_business_code_format],
    )
    building = models.CharField(max_length=100, blank=True)
    capacity = models.IntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(10000)],
    )

    class Meta:
        db_table = 'classrooms'
        constraints = [
            models.UniqueConstraint(
                Lower('room_code'),
                name='classrooms_room_code_ci_unique',
            ),
        ]

    def save(self, *args, **kwargs):
        update_fields = kwargs.get('update_fields')
        if self._state.adding or update_fields is None or 'room_code' in update_fields:
            self.room_code = self.room_code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.room_code


class AcademicTerm(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        ACTIVE = 'active', 'Active'
        CLOSED = 'closed', 'Closed'

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='academic_terms')
    academic_year = models.CharField(max_length=30)
    name = models.CharField(max_length=80)
    start_date = models.DateField()
    end_date = models.DateField()
    timezone = models.CharField(max_length=64, default=settings.TIME_ZONE)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)

    class Meta:
        db_table = 'academic_terms'
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=models.F('start_date')), name='terms_dates_in_order'),
            models.UniqueConstraint(
                'organization', Lower(Trim('academic_year')), Lower(Trim('name')), name='terms_org_year_name_unique',
            ),
        ]


class Subject(ArchiveableModel):
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name='subjects')
    teacher = models.ForeignKey(User, on_delete=models.CASCADE, related_name='subjects')
    subject_code = models.CharField(
        max_length=30,
        validators=[validate_business_code_format],
    )
    subject_name = models.CharField(max_length=150)
    academic_term = models.ForeignKey(
        AcademicTerm, on_delete=models.PROTECT, related_name='offerings', null=True, blank=True,
    )
    section = models.CharField(max_length=80, blank=True)

    class Meta:
        db_table = 'subjects'
        constraints = [
            models.UniqueConstraint(
                Lower('subject_code'),
                condition=Q(academic_term__isnull=True),
                name='subjects_legacy_code_unique',
            ),
            models.UniqueConstraint(
                'academic_term', Lower(Trim('subject_code')), Lower(Trim('section')),
                condition=Q(academic_term__isnull=False),
                name='subjects_term_code_section_unique',
            ),
            models.CheckConstraint(
                condition=Q(academic_term__isnull=True) | ~Q(section__regex=r'^\s*$'),
                name='subjects_term_requires_section',
            ),
        ]

    def save(self, *args, **kwargs):
        update_fields = kwargs.get('update_fields')
        if self._state.adding or update_fields is None or 'subject_code' in update_fields:
            self.subject_code = self.subject_code.strip().upper()
        if self._state.adding or update_fields is None or 'section' in update_fields:
            self.section = self.section.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.subject_code} - {self.subject_name}'


class ClassSchedule(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='weekly_slots')
    weekday = models.PositiveSmallIntegerField(validators=[MaxValueValidator(6)])
    start_time = models.TimeField()
    end_time = models.TimeField()
    effective_start = models.DateField()
    effective_end = models.DateField()
    dirty = models.BooleanField(default=True)
    removed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(weekday__lte=6), name='weekly_slot_weekday_valid'),
            models.CheckConstraint(condition=Q(end_time__gt=models.F('start_time')), name='weekly_slot_time_order'),
            models.CheckConstraint(condition=Q(effective_end__gte=models.F('effective_start')), name='weekly_slot_date_order'),
        ]


class ScheduledOccurrence(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='scheduled_dates')
    schedule = models.ForeignKey(ClassSchedule, on_delete=models.PROTECT, related_name='occurrences', null=True, blank=True)
    local_date = models.DateField()
    starts_at = models.DateTimeField(db_index=True)
    ends_at = models.DateTimeField()
    revision = models.PositiveIntegerField(default=1)
    cancelled = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(ends_at__gt=models.F('starts_at')), name='occurrence_time_order'),
            models.UniqueConstraint(fields=('schedule', 'local_date'), name='occurrence_slot_date_unique'),
        ]


class ScheduleStation(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    organization = models.OneToOneField(Organization, on_delete=models.PROTECT, related_name='schedule_station')
    generation = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(id=1), name='one_schedule_station')]


class ScheduleStationSignal(models.Model):
    class Component(models.TextChoices):
        CONTROLLER = 'controller', 'Camera controller'
        RECORDER = 'recorder', 'Recorder'

    component = models.CharField(max_length=12, choices=Component.choices, primary_key=True)
    station = models.ForeignKey(ScheduleStation, on_delete=models.CASCADE, related_name='signals')
    generation = models.PositiveIntegerField()
    idle = models.BooleanField()
    seen_at = models.DateTimeField()


class Camera(ArchiveableModel):
    class Position(models.TextChoices):
        FRONT = 'front', 'Front'
        LEFT = 'left', 'Left'
        RIGHT = 'right', 'Right'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Disabled'

    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name='cameras')
    camera_name = models.CharField(max_length=50)
    ip_address = models.GenericIPAddressField(
        protocol='IPv4',
        null=True,
        blank=True,
    )
    position = models.CharField(max_length=30, choices=Position.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        db_table = 'cameras'
        constraints = [
            models.UniqueConstraint(
                Lower('camera_name'),
                'classroom',
                name='cameras_name_classroom_ci_unique',
            ),
            models.UniqueConstraint(
                fields=('classroom', 'position'),
                name='cameras_classroom_position_unique',
            ),
        ]

    def __str__(self):
        return self.camera_name


class Presentation(ArchiveableModel):
    class FileType(models.TextChoices):
        PDF = 'pdf', 'PDF'
        PPTX = 'pptx', 'PowerPoint'

    class ProcessingStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        READY = 'ready', 'Ready'
        FAILED = 'failed', 'Failed'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='presentations')
    request_id = models.UUIDField(default=uuid4, editable=False)
    title = models.CharField(max_length=150)
    file_name = models.CharField(max_length=255)
    file_path = models.FileField(upload_to=presentation_upload_path, max_length=500)
    file_type = models.CharField(max_length=10, choices=FileType.choices, default=FileType.PDF)
    preview_path = models.FileField(
        upload_to=presentation_preview_path,
        max_length=500,
        blank=True,
    )
    processing_status = models.CharField(
        max_length=20,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.PENDING,
    )
    processing_error = models.TextField(blank=True)
    total_slides = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'presentations'
        constraints = [
            models.UniqueConstraint(
                fields=('user', 'request_id'),
                name='presentation_user_request_unique',
            ),
        ]

    def __str__(self):
        return self.title


class LessonProgress(models.Model):
    class State(models.TextChoices):
        ACTIVE = 'active', 'Active'
        SAVED = 'saved', 'Saved for Later'
        COMPLETED = 'completed', 'Completed'

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='lessons')
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='lessons')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='lessons')
    classroom = models.ForeignKey(Classroom, on_delete=models.PROTECT, related_name='lessons')
    presentation = models.ForeignKey(Presentation, on_delete=models.PROTECT, related_name='lessons')
    last_slide = models.ForeignKey('PresentationSlide', on_delete=models.PROTECT, related_name='lessons')
    state = models.CharField(max_length=12, choices=State.choices, default=State.ACTIVE)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lesson_progress'
        constraints = [
            models.CheckConstraint(condition=Q(revision__gte=1), name='lesson_revision_positive'),
            models.CheckConstraint(
                condition=Q(state__in=('active', 'saved', 'completed')),
                name='lesson_state_valid',
            ),
        ]


class ClassroomSession(ArchiveableModel):
    class EndAction(models.TextChoices):
        SAVE = 'save', 'Save & Continue Later'
        FINISH = 'finish', 'Finish Lesson'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sessions')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='sessions')
    presentation = models.ForeignKey(Presentation, on_delete=models.PROTECT, related_name='sessions')
    session_date = models.DateField()
    prepared_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    lesson = models.ForeignKey(
        LessonProgress, on_delete=models.PROTECT, related_name='meetings', null=True, blank=True,
    )
    continued_from = models.ForeignKey(
        'self', on_delete=models.PROTECT, related_name='continuations', null=True, blank=True,
    )
    continuation_request_id = models.UUIDField(null=True, blank=True)
    end_action = models.CharField(max_length=6, choices=EndAction.choices, blank=True, default='')
    occurrence = models.ForeignKey(
        ScheduledOccurrence, on_delete=models.PROTECT, null=True, blank=True, related_name='meetings',
    )
    reserved_room = models.ForeignKey(
        Classroom, on_delete=models.PROTECT, null=True, blank=True, related_name='+',
    )
    scheduled_station = models.ForeignKey(
        ScheduleStation, on_delete=models.PROTECT, null=True, blank=True, related_name='meetings',
    )
    scheduled_starts_at = models.DateTimeField(null=True, blank=True)
    scheduled_ends_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'classroom_sessions'
        constraints = [
            models.UniqueConstraint(fields=('occurrence',), condition=Q(ended_at__isnull=True), name='one_open_meeting_per_occurrence'),
            models.UniqueConstraint(fields=('reserved_room',), condition=Q(ended_at__isnull=True), name='one_open_scheduled_room'),
            models.UniqueConstraint(fields=('scheduled_station',), condition=Q(ended_at__isnull=True), name='one_open_scheduled_station'),
            models.CheckConstraint(
                condition=Q(occurrence__isnull=True, reserved_room__isnull=True, scheduled_station__isnull=True,
                            scheduled_starts_at__isnull=True, scheduled_ends_at__isnull=True)
                | Q(occurrence__isnull=False, reserved_room__isnull=False, scheduled_station__isnull=False,
                    scheduled_starts_at__isnull=False, scheduled_ends_at__gt=models.F('scheduled_starts_at'), scheduled_ends_at__isnull=False),
                name='meeting_schedule_fields_valid',
            ),
            models.UniqueConstraint(
                fields=('user',),
                condition=Q(ended_at__isnull=True),
                name='one_active_session_per_user',
            ),
            models.UniqueConstraint(
                fields=('lesson',),
                condition=Q(lesson__isnull=False, ended_at__isnull=True),
                name='one_open_meeting_per_lesson',
            ),
            models.UniqueConstraint(
                fields=('continued_from',),
                condition=Q(continued_from__isnull=False),
                name='one_continuation_per_meeting',
            ),
            models.UniqueConstraint(
                fields=('user', 'continuation_request_id'),
                condition=Q(continuation_request_id__isnull=False),
                name='continuation_request_unique',
            ),
            models.CheckConstraint(
                condition=Q(end_action='') | Q(
                    end_action__in=('save', 'finish'), lesson__isnull=False,
                    started_at__isnull=False, ended_at__isnull=False,
                ),
                name='meeting_end_action_valid',
            ),
            models.CheckConstraint(
                condition=(
                    Q(continued_from__isnull=True, continuation_request_id__isnull=True)
                    | Q(continued_from__isnull=False, continuation_request_id__isnull=False, lesson__isnull=False)
                ),
                name='meeting_continuation_valid',
            ),
            models.CheckConstraint(
                condition=(
                    Q(lesson__isnull=True) | Q(ended_at__isnull=True, end_action='')
                    | Q(ended_at__isnull=False, started_at__isnull=False, end_action__in=('save', 'finish'))
                ),
                name='meeting_tracked_outcome',
            ),
        ]


class PresentationSlide(models.Model):
    presentation = models.ForeignKey(Presentation, on_delete=models.CASCADE, related_name='slides')
    slide_number = models.IntegerField()
    slide_title = models.CharField(max_length=150, blank=True)
    image_path = models.FileField(
        upload_to=presentation_slide_path,
        max_length=500,
        blank=True,
    )

    class Meta:
        db_table = 'presentation_slides'
        ordering = ('slide_number',)
        constraints = [
            models.UniqueConstraint(
                fields=('presentation', 'slide_number'),
                name='presentation_slide_number_unique',
            ),
        ]

    def __str__(self):
        return f'{self.presentation.title} - Slide {self.slide_number}'


class SessionCamera(models.Model):
    session = models.ForeignKey(ClassroomSession, on_delete=models.CASCADE, related_name='session_cameras')
    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name='session_cameras')

    class Meta:
        db_table = 'session_cameras'
        constraints = [
            models.UniqueConstraint(
                fields=('session', 'camera'),
                name='session_camera_unique',
            ),
        ]


class SlideEvent(models.Model):
    session = models.ForeignKey(ClassroomSession, on_delete=models.CASCADE, related_name='slide_events')
    slide = models.ForeignKey(PresentationSlide, on_delete=models.CASCADE, related_name='slide_events')
    entered_at = models.DateTimeField()
    disengagement_alert_active = models.BooleanField(default=False)

    class Meta:
        db_table = 'slide_events'


class EngagementSummary(models.Model):
    event = models.ForeignKey(SlideEvent, on_delete=models.CASCADE, related_name='summaries')
    camera = models.ForeignKey(
        Camera,
        on_delete=models.PROTECT,
        related_name='official_engagement_summaries',
        null=True,
        blank=True,
    )
    engaged_count = models.IntegerField(default=0)
    attentive_count = models.IntegerField(default=0)
    confused_count = models.IntegerField(default=0)
    bored_count = models.IntegerField(default=0)
    disengaged_count = models.IntegerField(default=0)
    total_detected = models.IntegerField(default=0)
    unclassified_count = models.IntegerField(default=0)
    average_confidence = models.DecimalField(max_digits=5, decimal_places=2)
    captured_at = models.DateTimeField(default=timezone.now)
    ingestion_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    schema_version = models.PositiveSmallIntegerField(default=1)
    pipeline_version = models.CharField(max_length=50, default='legacy')
    diagnostics = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'engagement_summaries'


class CameraWorkerStatus(models.Model):
    class State(models.TextChoices):
        STARTING = 'starting', 'Starting'
        ONLINE = 'online', 'Online'
        RECONNECTING = 'reconnecting', 'Reconnecting'
        OFFLINE = 'offline', 'Offline'
        STOPPED = 'stopped', 'Stopped'

    class SourceType(models.TextChoices):
        SIMULATED = 'simulated', 'Simulated'
        LIVE = 'live', 'Live'

    class Reason(models.TextChoices):
        NONE = '', 'None'
        PROCESSING = 'processing', 'Processing'
        SOURCE_UNAVAILABLE = 'source_unavailable', 'Source unavailable'
        READ_FAILED = 'read_failed', 'Stream interrupted'
        RETRY_EXHAUSTED = 'retry_exhausted', 'Retry limit reached'
        HEARTBEAT_STALE = 'heartbeat_stale', 'Heartbeat is stale'
        SESSION_ENDED = 'session_ended', 'Session ended'
        SHUTDOWN = 'shutdown', 'Controller stopped'

    session = models.ForeignKey(
        ClassroomSession,
        on_delete=models.CASCADE,
        related_name='camera_worker_statuses',
    )
    camera = models.ForeignKey(
        Camera,
        on_delete=models.CASCADE,
        related_name='worker_statuses',
    )
    state = models.CharField(max_length=20, choices=State.choices)
    source_type = models.CharField(max_length=20, choices=SourceType.choices)
    reason = models.CharField(max_length=30, choices=Reason.choices, blank=True)
    pipeline_version = models.CharField(max_length=50)
    analysis_rate = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    yolo_candidates = models.PositiveIntegerField(default=0)
    valid_faces = models.PositiveIntegerField(default=0)
    confirmed_students = models.PositiveIntegerField(default=0)
    unclassified_students = models.PositiveIntegerField(default=0)
    latest_counts = models.JSONField(default=dict)
    last_heartbeat = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'camera_worker_statuses'
        constraints = [
            models.UniqueConstraint(
                fields=('session', 'camera'),
                name='camera_worker_session_camera_unique',
            ),
        ]
        indexes = [
            models.Index(fields=('session', 'last_heartbeat'), name='camera_worker_session_hb'),
        ]


class EngagementAlert(models.Model):
    summary = models.ForeignKey(EngagementSummary, on_delete=models.CASCADE, related_name='alerts')
    alert_type = models.CharField(max_length=50)
    alert_message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'engagement_alerts'


class Report(models.Model):
    session = models.ForeignKey(ClassroomSession, on_delete=models.CASCADE, related_name='reports')
    generated_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reports')
    report_type = models.CharField(max_length=50)
    report_path = models.CharField(max_length=255)
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'reports'


class SystemLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='logs')
    activity = models.TextField()
    ip_address = models.CharField(max_length=45, blank=True)
    logged_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'system_logs'
