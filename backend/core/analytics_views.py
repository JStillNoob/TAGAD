from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from .analytics import build_session_analytics, previous_compatible_session
from .lifecycle import filter_lifecycle
from .models import User
from .pagination import paginated_response
from .permissions import IsOrganizationAdmin, IsOrganizationUser
from .presentation_analytics import build_presentation_detail, build_presentation_insights
from .report_generation import analytics_csv_content
from .session_access import meeting_context, sessions_for_user
from .teacher_analytics import build_teacher_ranking, build_teacher_ranking_detail
from .views import _log_activity


def _previous_session(request, session):
    return previous_compatible_session(
        session,
        queryset=sessions_for_user(request.user),
    )


class AnalyticsSessionMixin:
    permission_classes = [IsOrganizationUser]

    def get_session(self, request, pk):
        return get_object_or_404(
            sessions_for_user(request.user).filter(started_at__isnull=False),
            pk=pk,
        )

    def get_analytics(self, request, session):
        return build_session_analytics(
            session,
            previous_session=_previous_session(request, session),
        )


class AnalyticsSessionListView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        sessions = filter_lifecycle(
            sessions_for_user(request.user),
            request.query_params.get('lifecycle'),
        ).filter(started_at__isnull=False).order_by('-started_at', '-pk')
        search = request.query_params.get('search', '').strip()
        if search:
            sessions = sessions.filter(
                Q(subject__subject_code__icontains=search)
                | Q(subject__subject_name__icontains=search)
                | Q(subject__classroom__room_code__icontains=search)
                | Q(user__username__icontains=search)
            )
        session_status = request.query_params.get('status', '').strip()
        if session_status == 'ongoing':
            sessions = sessions.filter(ended_at__isnull=True)
        elif session_status == 'completed':
            sessions = sessions.filter(ended_at__isnull=False)

        def serialize(page):
            return [
                {
                    **meeting_context(session),
                    'id': session.pk,
                    'subject_code': session.subject.subject_code,
                    'subject_name': session.subject.subject_name,
                    'presentation_title': session.presentation.title if session.presentation_id else '',
                    'classroom': session.subject.classroom.room_code,
                    'teacher_name': session.user.get_full_name() or session.user.username,
                    'session_date': session.session_date,
                    'started_at': session.started_at,
                    'ended_at': session.ended_at,
                    'status': 'completed' if session.ended_at else 'ongoing',
                    'archived_at': session.archived_at,
                    'is_archived': session.is_archived,
                }
                for session in page
            ]

        return paginated_response(request, sessions, serialize)


class SessionAnalyticsView(AnalyticsSessionMixin, APIView):
    def get(self, request, pk):
        session = self.get_session(request, pk)
        return Response(self.get_analytics(request, session))


class SessionAnalyticsCsvView(AnalyticsSessionMixin, APIView):
    def get(self, request, pk):
        session = self.get_session(request, pk)
        analytics = self.get_analytics(request, session)
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="analytics-session-{session.pk}.csv"'
        response.write(analytics_csv_content(analytics))
        _log_activity(request, f'Downloaded analytics CSV for classroom session {session.pk}.')
        return response


class PresentationInsightsListView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        group_by = request.query_params.get('group_by', 'presentation').strip().lower()
        search = request.query_params.get('search', '').strip()
        raw_subject = request.query_params.get('subject', '').strip()
        subject_id = None
        if raw_subject:
            try:
                subject_id = int(raw_subject)
            except ValueError:
                return Response({'subject': ['Select a valid subject.']}, status=400)
        teacher = request.user if request.user.role == User.Role.TEACHER else None
        payload = build_presentation_insights(
            request.user.organization,
            teacher=teacher,
            group_by=group_by,
            search=search,
            subject_id=subject_id,
        )
        return Response(payload)


class PresentationInsightsDetailView(APIView):
    permission_classes = [IsOrganizationUser]

    def get(self, request):
        group_by = request.query_params.get('group_by', 'presentation').strip().lower()
        key = request.query_params.get('key', '').strip()
        teacher = request.user if request.user.role == User.Role.TEACHER else None
        detail = build_presentation_detail(
            request.user.organization,
            teacher=teacher,
            group_by=group_by,
            key=key,
        )
        if detail is None:
            return Response({'detail': 'Presentation analytics not found.'}, status=404)
        return Response(detail)


class TeacherRankingListView(APIView):
    permission_classes = [IsOrganizationAdmin]

    def get(self, request):
        search = request.query_params.get('search', '').strip()
        presentation_key = request.query_params.get('presentation', '').strip()
        raw_subject = request.query_params.get('subject', '').strip()
        subject_id = None
        if raw_subject:
            try:
                subject_id = int(raw_subject)
            except ValueError:
                return Response({'subject': ['Select a valid subject.']}, status=400)
        payload = build_teacher_ranking(
            request.user.organization,
            search=search,
            subject_id=subject_id,
            presentation_key=presentation_key,
        )
        return Response(payload)


class TeacherRankingDetailView(APIView):
    permission_classes = [IsOrganizationAdmin]

    def get(self, request, teacher_id):
        presentation_key = request.query_params.get('presentation', '').strip()
        raw_subject = request.query_params.get('subject', '').strip()
        subject_id = None
        if raw_subject:
            try:
                subject_id = int(raw_subject)
            except ValueError:
                return Response({'subject': ['Select a valid subject.']}, status=400)
        detail = build_teacher_ranking_detail(
            request.user.organization,
            teacher_id,
            subject_id=subject_id,
            presentation_key=presentation_key,
        )
        if detail is None:
            return Response({'detail': 'Teacher ranking data not found.'}, status=404)
        return Response(detail)
