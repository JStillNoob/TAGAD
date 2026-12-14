from collections import defaultdict

from django.db.models import Q

from .analytics import CATEGORIES, _percentage, engaged_percentage
from .models import ClassroomSession, Subject
from .presentation_analytics import (
    DATA_SOURCE_LABELS,
    MAX_PROGRESS_POINTS,
    TREND_THRESHOLD,
    _aggregate_session_metrics,
    _classify_source,
    _normalize_title_key,
)


def _session_presentation_title(session):
    if not session.presentation_id:
        return 'Untitled Presentation'
    return (session.presentation.title or session.presentation.file_name or 'Untitled Presentation').strip()


def _org_teacher_sessions(organization, *, subject_id=None, presentation_key='', search='', teacher_id=None):
    queryset = (
        ClassroomSession.objects.select_related(
            'presentation',
            'subject',
            'subject__classroom',
            'user',
        )
        .filter(
            subject__classroom__organization=organization,
            archived_at__isnull=True,
            started_at__isnull=False,
            presentation__isnull=False,
            presentation__archived_at__isnull=True,
            subject__archived_at__isnull=True,
            subject__classroom__archived_at__isnull=True,
        )
        .order_by('-started_at', '-pk')
    )
    if teacher_id is not None:
        queryset = queryset.filter(user_id=teacher_id)
    if subject_id:
        queryset = queryset.filter(subject_id=subject_id)
    if search:
        queryset = queryset.filter(
            Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
            | Q(user__username__icontains=search)
            | Q(user__email__icontains=search)
            | Q(subject__subject_code__icontains=search)
            | Q(subject__subject_name__icontains=search)
            | Q(presentation__title__icontains=search)
        )

    sessions = list(queryset)
    normalized_filter = _normalize_title_key(presentation_key) if presentation_key else ''
    if normalized_filter:
        sessions = [
            s for s in sessions
            if _normalize_title_key(_session_presentation_title(s)) == normalized_filter
        ]
    return sessions


def _build_teacher_summary(teacher, sessions, session_totals, alert_maps):
    alerts_by_session, _ = alert_maps
    totals = {cat: 0 for cat in CATEGORIES}
    total_classified = 0
    total_alerts = 0
    has_pipeline = False
    has_simulator = False
    subject_codes = set()
    presentation_titles = {}
    session_engagements = []
    chronological = []

    for session in sessions:
        subject_codes.add(session.subject.subject_code)
        title = _session_presentation_title(session)
        presentation_titles.setdefault(_normalize_title_key(title), title)
        sid = session.pk
        total_alerts += alerts_by_session.get(sid, 0)

        st = session_totals.get(sid)
        if st:
            for cat in CATEGORIES:
                totals[cat] += st[cat]
            total_classified += st['classified']
            has_pipeline = has_pipeline or st['has_pipeline']
            has_simulator = has_simulator or st['has_simulator']
            eng = engaged_percentage(st['engaged'], st['classified'])
            if eng is not None:
                session_engagements.append(eng)
                chronological.append((session.started_at, session.pk, eng))

    improvement = None
    if len(chronological) >= 2:
        chronological.sort(key=lambda item: (item[0], item[1]))
        first_eng = chronological[0][2]
        latest_eng = chronological[-1][2]
        change = round(latest_eng - first_eng, 1)
        if change >= TREND_THRESHOLD:
            trend_status = 'improving'
        elif change <= -TREND_THRESHOLD:
            trend_status = 'declining'
        else:
            trend_status = 'steady'
        improvement = {
            'first_engagement': first_eng,
            'latest_engagement': latest_eng,
            'change': change,
            'status': trend_status,
        }

    source_type = _classify_source(has_pipeline, has_simulator)
    avg_eng = engaged_percentage(totals['engaged'], total_classified)
    latest_date = max((s.session_date for s in sessions if s.session_date), default=None)
    teacher_name = (teacher.get_full_name() or teacher.username).strip()

    row = {
        'teacher_id': teacher.pk,
        'teacher_name': teacher_name,
        'username': teacher.username,
        'role': teacher.role,
        'rank': None,
        'session_count': len(sessions),
        'sessions_with_data': len(session_engagements),
        'presentation_count': len(presentation_titles),
        'presentations': sorted(presentation_titles.values(), key=str.lower),
        'subjects': sorted(subject_codes),
        'average_engagement': avg_eng,
        'distribution': {
            cat: _percentage(totals[cat], total_classified)
            for cat in CATEGORIES
        },
        'total_classified': total_classified,
        'high_session_engagement': max(session_engagements) if session_engagements else None,
        'low_session_engagement': min(session_engagements) if session_engagements else None,
        'improvement': improvement,
        'total_alerts': total_alerts,
        'data_source': source_type,
        'data_source_label': DATA_SOURCE_LABELS[source_type],
        'last_session_date': latest_date.isoformat() if latest_date else None,
    }
    return row, totals['engaged'], total_classified


def _build_teacher_progress(teacher_name, sessions, session_totals):
    chronological = []
    for session in sorted(sessions, key=lambda item: (item.started_at, item.pk)):
        st = session_totals.get(session.pk)
        if not st or not st['classified']:
            continue
        eng = engaged_percentage(st['engaged'], st['classified'])
        if eng is None:
            continue
        date_label = session.session_date.strftime('%b %d') if session.session_date else f'#{session.pk}'
        chronological.append({
            'session_id': session.pk,
            'session_date': session.session_date.isoformat() if session.session_date else None,
            'label': f'{date_label} · {session.subject.subject_code}',
            'presentation_title': _session_presentation_title(session),
            'subject_code': session.subject.subject_code,
            'average_engagement': eng,
        })

    points = chronological[-MAX_PROGRESS_POINTS:]
    count = len(chronological)
    if count < 2:
        return {
            'status': 'insufficient',
            'delta': None,
            'earlier_average': None,
            'recent_average': chronological[0]['average_engagement'] if count == 1 else None,
            'sessions_analyzed': count,
            'takeaway': f'{teacher_name} needs at least 2 analyzed sessions under this filter to chart engagement progression.',
            'points': points,
        }

    midpoint = count // 2
    earlier = chronological[:midpoint]
    recent = chronological[midpoint:]
    earlier_avg = round(sum(item['average_engagement'] for item in earlier) / len(earlier), 1)
    recent_avg = round(sum(item['average_engagement'] for item in recent) / len(recent), 1)
    delta = round(recent_avg - earlier_avg, 1)

    if delta >= TREND_THRESHOLD:
        status_key = 'improving'
        takeaway = (
            f"{teacher_name}'s recent classes averaged {recent_avg}% engagement (+{delta}% above earlier sessions)."
        )
    elif delta <= -TREND_THRESHOLD:
        status_key = 'declining'
        takeaway = (
            f"{teacher_name}'s recent classes averaged {recent_avg}% ({delta}% vs earlier sessions) — review recent sessions below for coaching opportunities."
        )
    else:
        status_key = 'steady'
        sign = '+' if delta > 0 else ''
        takeaway = (
            f"{teacher_name}'s engagement held steady at {recent_avg}% ({sign}{delta}% vs earlier sessions)."
        )

    return {
        'status': status_key,
        'delta': delta,
        'earlier_average': earlier_avg,
        'recent_average': recent_avg,
        'sessions_analyzed': count,
        'takeaway': takeaway,
        'points': points,
    }


def _presentation_filter_options(organization):
    all_sessions = _org_teacher_sessions(organization)
    title_map = {}
    counts = defaultdict(int)
    for session in all_sessions:
        title = _session_presentation_title(session)
        key = _normalize_title_key(title)
        title_map.setdefault(key, title)
        counts[key] += 1
    options = [
        {
            'key': key,
            'title': title_map[key],
            'session_count': counts[key],
        }
        for key in title_map
    ]
    options.sort(key=lambda item: (-item['session_count'], item['title'].lower()))
    return options


def build_teacher_ranking(organization, *, search='', subject_id=None, presentation_key=''):
    sessions = _org_teacher_sessions(
        organization,
        subject_id=subject_id,
        presentation_key=presentation_key,
        search=search,
    )
    session_ids = [s.pk for s in sessions]
    session_totals, _, alert_maps = _aggregate_session_metrics(session_ids)

    grouped = defaultdict(list)
    teachers_by_id = {}
    for session in sessions:
        grouped[session.user_id].append(session)
        teachers_by_id.setdefault(session.user_id, session.user)

    results = []
    grand_engaged = 0
    grand_classified = 0
    for tid, teacher_sessions in grouped.items():
        row, t_engaged, t_classified = _build_teacher_summary(
            teachers_by_id[tid],
            teacher_sessions,
            session_totals,
            alert_maps,
        )
        results.append(row)
        grand_engaged += t_engaged
        grand_classified += t_classified

    results.sort(
        key=lambda item: (
            item['average_engagement'] is None,
            -(item['average_engagement'] or 0),
            -item['session_count'],
            item['teacher_name'].lower(),
        )
    )

    rank_counter = 1
    analyzed = []
    for item in results:
        if item['average_engagement'] is not None:
            item['rank'] = rank_counter
            rank_counter += 1
            analyzed.append(item)

    top_teacher = None
    needs_support_teacher = None
    if analyzed:
        top = analyzed[0]
        top_teacher = {
            'teacher_id': top['teacher_id'],
            'teacher_name': top['teacher_name'],
            'average_engagement': top['average_engagement'],
            'session_count': top['session_count'],
        }
        if len(analyzed) >= 2:
            low = analyzed[-1]
            needs_support_teacher = {
                'teacher_id': low['teacher_id'],
                'teacher_name': low['teacher_name'],
                'average_engagement': low['average_engagement'],
                'session_count': low['session_count'],
            }

    subjects = list(
        Subject.objects.filter(
            classroom__organization=organization,
            archived_at__isnull=True,
            classroom__archived_at__isnull=True,
        )
        .order_by('subject_code', 'subject_name')
        .values('id', 'subject_code', 'subject_name')
    )
    presentations = _presentation_filter_options(organization)
    normalized_filter = _normalize_title_key(presentation_key) if presentation_key else ''
    selected_pres = next((p['title'] for p in presentations if p['key'] == normalized_filter), '')

    return {
        'selected_presentation': normalized_filter,
        'selected_presentation_title': selected_pres,
        'summary': {
            'teachers_analyzed': len(analyzed),
            'total_teachers': len(results),
            'total_sessions': len(sessions),
            'overall_average_engagement': engaged_percentage(grand_engaged, grand_classified),
            'top_teacher': top_teacher,
            'needs_support_teacher': needs_support_teacher,
        },
        'presentations': presentations,
        'subjects': [
            {
                'id': item['id'],
                'label': f"{item['subject_code']} — {item['subject_name']}",
            }
            for item in subjects
        ],
        'results': results,
    }


def build_teacher_ranking_detail(organization, teacher_id, *, subject_id=None, presentation_key=''):
    sessions = _org_teacher_sessions(
        organization,
        subject_id=subject_id,
        presentation_key=presentation_key,
        teacher_id=teacher_id,
    )
    if not sessions:
        return None

    session_ids = [s.pk for s in sessions]
    session_totals, _, alert_maps = _aggregate_session_metrics(session_ids)
    alerts_by_session, _ = alert_maps
    teacher = sessions[0].user

    teacher_summary, _, _ = _build_teacher_summary(
        teacher,
        sessions,
        session_totals,
        alert_maps,
    )
    progress = _build_teacher_progress(
        teacher_summary['teacher_name'],
        sessions,
        session_totals,
    )

    pres_buckets = defaultdict(lambda: {'title': '', 'sessions': 0, 'engaged': 0, 'classified': 0, 'alerts': 0})
    session_rows = []
    for session in sessions:
        sid = session.pk
        title = _session_presentation_title(session)
        title_key = _normalize_title_key(title)
        st = session_totals.get(sid)
        classified = st['classified'] if st else 0
        engaged = st['engaged'] if st else 0
        avg_eng = engaged_percentage(engaged, classified) if st else None
        source_type = _classify_source(st['has_pipeline'], st['has_simulator']) if st else 'none'
        alerts = alerts_by_session.get(sid, 0)

        bucket = pres_buckets[title_key]
        bucket['title'] = bucket['title'] or title
        bucket['sessions'] += 1
        bucket['engaged'] += engaged
        bucket['classified'] += classified
        bucket['alerts'] += alerts

        session_rows.append({
            'id': sid,
            'session_date': session.session_date.isoformat() if session.session_date else None,
            'started_at': session.started_at.isoformat() if session.started_at else None,
            'ended_at': session.ended_at.isoformat() if session.ended_at else None,
            'status': 'completed' if session.ended_at else 'ongoing',
            'presentation_id': session.presentation_id,
            'presentation_title': title,
            'subject_code': session.subject.subject_code,
            'subject_name': session.subject.subject_name,
            'classroom': session.subject.classroom.room_code,
            'average_engagement': avg_eng,
            'total_classified': classified,
            'alerts': alerts,
            'data_source': source_type,
            'data_source_label': DATA_SOURCE_LABELS[source_type],
        })

    presentation_rows = [
        {
            'key': key,
            'title': bucket['title'],
            'session_count': bucket['sessions'],
            'average_engagement': engaged_percentage(bucket['engaged'], bucket['classified']),
            'total_alerts': bucket['alerts'],
        }
        for key, bucket in pres_buckets.items()
    ]
    presentation_rows.sort(
        key=lambda item: (item['average_engagement'] is None, -(item['average_engagement'] or 0), item['title'].lower())
    )

    return {
        'teacher': teacher_summary,
        'progress': progress,
        'presentations': presentation_rows,
        'sessions': session_rows,
    }
