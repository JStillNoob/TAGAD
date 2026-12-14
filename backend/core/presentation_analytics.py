from collections import defaultdict

from django.db.models import Count, Q, Sum

from .analytics import CATEGORIES, _percentage, engaged_percentage
from .engagement_pipeline import SIMULATOR_PIPELINE_VERSION
from .models import ClassroomSession, EngagementSummary, SlideEvent, Subject


DATA_SOURCE_LABELS = {
    'pipeline': 'Official pipeline',
    'simulator': 'Simulator',
    'mixed': 'Mixed sources',
    'none': 'No data',
}

TREND_THRESHOLD = 3.0
MAX_PROGRESS_POINTS = 12


def _classify_source(has_pipeline, has_simulator):
    if has_pipeline and has_simulator:
        return 'mixed'
    if has_pipeline:
        return 'pipeline'
    if has_simulator:
        return 'simulator'
    return 'none'


def _normalize_title_key(title):
    return ' '.join((title or '').strip().lower().split())


def _org_presentation_sessions(organization, *, teacher=None, search='', subject_id=None):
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
    if teacher is not None:
        queryset = queryset.filter(user=teacher)
    if subject_id:
        queryset = queryset.filter(subject_id=subject_id)
    if search:
        queryset = queryset.filter(
            Q(presentation__title__icontains=search)
            | Q(presentation__file_name__icontains=search)
            | Q(subject__subject_code__icontains=search)
            | Q(subject__subject_name__icontains=search)
        )
    return list(queryset)


def _aggregate_session_metrics(session_ids):
    if not session_ids:
        return {}, {}, {}

    slide_rows = (
        EngagementSummary.objects.filter(event__session_id__in=session_ids)
        .values(
            'event__session_id',
            'event__slide__slide_number',
            'event__slide__slide_title',
        )
        .annotate(
            engaged=Sum('engaged_count'),
            attentive=Sum('attentive_count'),
            confused=Sum('confused_count'),
            bored=Sum('bored_count'),
            disengaged=Sum('disengaged_count'),
            pipeline_windows=Count('id', filter=~Q(pipeline_version=SIMULATOR_PIPELINE_VERSION)),
            simulator_windows=Count('id', filter=Q(pipeline_version=SIMULATOR_PIPELINE_VERSION)),
        )
    )

    session_totals = defaultdict(lambda: {
        'engaged': 0,
        'attentive': 0,
        'confused': 0,
        'bored': 0,
        'disengaged': 0,
        'classified': 0,
        'has_pipeline': False,
        'has_simulator': False,
    })
    session_slides = defaultdict(list)

    for row in slide_rows:
        sid = row['event__session_id']
        counts = {cat: int(row[cat] or 0) for cat in CATEGORIES}
        classified = sum(counts.values())
        has_pipeline = bool(row['pipeline_windows'])
        has_simulator = bool(row['simulator_windows'])

        totals = session_totals[sid]
        for cat in CATEGORIES:
            totals[cat] += counts[cat]
        totals['classified'] += classified
        totals['has_pipeline'] = totals['has_pipeline'] or has_pipeline
        totals['has_simulator'] = totals['has_simulator'] or has_simulator

        session_slides[sid].append({
            'slide_number': row['event__slide__slide_number'],
            'slide_title': row['event__slide__slide_title'] or '',
            **counts,
            'classified': classified,
        })

    alert_rows = (
        SlideEvent.objects.filter(
            session_id__in=session_ids,
            disengagement_alert_active=True,
        )
        .values('session_id', 'slide__slide_number')
        .annotate(alerts=Count('id'))
    )
    alerts_by_session = defaultdict(int)
    alerts_by_session_slide = defaultdict(int)
    for row in alert_rows:
        sid = row['session_id']
        slide_num = row['slide__slide_number']
        count = int(row['alerts'] or 0)
        alerts_by_session[sid] += count
        alerts_by_session_slide[(sid, slide_num)] += count

    return session_totals, session_slides, (alerts_by_session, alerts_by_session_slide)


def _group_key_and_title(session, group_by):
    title = (session.presentation.title or session.presentation.file_name or 'Untitled Presentation').strip()
    if group_by == 'title':
        return _normalize_title_key(title), title
    return str(session.presentation_id), title


def _build_group_summary(key, group_by, title, sessions, session_totals, session_slides, alert_maps):
    alerts_by_session, alerts_by_session_slide = alert_maps
    deck_ids = set()
    subject_codes = set()
    teacher_names = set()
    totals = {cat: 0 for cat in CATEGORIES}
    total_classified = 0
    total_alerts = 0
    has_pipeline = False
    has_simulator = False
    session_engagements = []
    chronological_engagements = []
    slide_buckets = defaultdict(lambda: {
        'title': '',
        'sessions': set(),
        'engaged': 0,
        'attentive': 0,
        'confused': 0,
        'bored': 0,
        'disengaged': 0,
        'classified': 0,
        'alerts': 0,
    })

    for session in sessions:
        deck_ids.add(session.presentation_id)
        subject_codes.add(session.subject.subject_code)
        teacher_names.add(session.user.get_full_name() or session.user.username)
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
                chronological_engagements.append((session.started_at, session.pk, eng))

        for slide in session_slides.get(sid, []):
            num = slide['slide_number']
            bucket = slide_buckets[num]
            if not bucket['title'] and slide['slide_title']:
                bucket['title'] = slide['slide_title']
            bucket['sessions'].add(sid)
            for cat in CATEGORIES:
                bucket[cat] += slide[cat]
            bucket['classified'] += slide['classified']
            bucket['alerts'] += alerts_by_session_slide.get((sid, num), 0)

    slides_summary = []
    for num in sorted(slide_buckets):
        bucket = slide_buckets[num]
        classified = bucket['classified']
        slides_summary.append({
            'slide_number': num,
            'title': bucket['title'] or f'Slide {num}',
            'session_count': len(bucket['sessions']),
            'total_classified': classified,
            'engaged': _percentage(bucket['engaged'], classified),
            'attentive': _percentage(bucket['attentive'], classified),
            'confused': _percentage(bucket['confused'], classified),
            'bored': _percentage(bucket['bored'], classified),
            'disengaged': _percentage(bucket['disengaged'], classified),
            'alerts': bucket['alerts'],
        })

    slides_with_data = [row for row in slides_summary if row['engaged'] is not None]
    best_slide = None
    lowest_slide = None
    if slides_with_data:
        best = max(slides_with_data, key=lambda r: (r['engaged'], -r['slide_number']))
        worst = min(slides_with_data, key=lambda r: (r['engaged'], r['slide_number']))
        best_slide = {
            'slide_number': best['slide_number'],
            'title': best['title'],
            'engaged': best['engaged'],
        }
        lowest_slide = {
            'slide_number': worst['slide_number'],
            'title': worst['title'],
            'engaged': worst['engaged'],
            'disengaged': worst['disengaged'],
        }

    source_type = _classify_source(has_pipeline, has_simulator)
    avg_eng = engaged_percentage(totals['engaged'], total_classified)
    latest_date = max((s.session_date for s in sessions if s.session_date), default=None)

    improvement = None
    if len(chronological_engagements) >= 2:
        chronological_engagements.sort(key=lambda item: (item[0], item[1]))
        first_eng = chronological_engagements[0][2]
        latest_eng = chronological_engagements[-1][2]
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

    group_dict = {
        'key': key,
        'group_by': group_by,
        'title': title,
        'deck_count': len(deck_ids),
        'session_count': len(sessions),
        'sessions_with_data': len(session_engagements),
        'subjects': sorted(subject_codes),
        'teachers': sorted(teacher_names),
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
        'best_slide': best_slide,
        'lowest_slide': lowest_slide,
        'data_source': source_type,
        'data_source_label': DATA_SOURCE_LABELS[source_type],
        'last_session_date': latest_date.isoformat() if latest_date else None,
    }
    return group_dict, slides_summary, totals['engaged'], total_classified


def _build_progress_summary(sessions, session_totals, *, is_teacher=False):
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
            'presentation_title': (session.presentation.title or session.presentation.file_name or 'Untitled').strip(),
            'subject_code': session.subject.subject_code,
            'average_engagement': eng,
        })

    points = chronological[-MAX_PROGRESS_POINTS:]
    count = len(chronological)
    if count < 2:
        takeaway = (
            'Conduct at least 2 sessions with engagement data to track whether your teaching adjustments are lifting engagement.'
            if is_teacher
            else 'Collect at least 2 analyzed sessions to track school-wide engagement growth over time.'
        )
        return {
            'status': 'insufficient',
            'delta': None,
            'earlier_average': None,
            'recent_average': chronological[0]['average_engagement'] if count == 1 else None,
            'latest_engagement': chronological[-1]['average_engagement'] if count == 1 else None,
            'best_engagement': chronological[0]['average_engagement'] if count == 1 else None,
            'sessions_analyzed': count,
            'takeaway': takeaway,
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
            f'Your recent sessions averaged {recent_avg}% engagement (+{delta}% above earlier classes). Your pacing and slide refinements are improving student engagement.'
            if is_teacher
            else f'Recent sessions averaged {recent_avg}% engagement (+{delta}% above earlier classes), showing positive instructional momentum.'
        )
    elif delta <= -TREND_THRESHOLD:
        status_key = 'declining'
        takeaway = (
            f'Recent sessions averaged {recent_avg}% ({delta}% vs earlier classes). Select your lowest-ranked presentation below to revise the weakest slides.'
            if is_teacher
            else f'Recent sessions averaged {recent_avg}% ({delta}% vs earlier classes). Review the lowest-ranked presentations below for slide-level coaching priorities.'
        )
    else:
        status_key = 'steady'
        sign = '+' if delta > 0 else ''
        takeaway = (
            f'Your engagement is holding steady at {recent_avg}% ({sign}{delta}% vs earlier classes). Compare your top and lowest presentations below to replicate high-engagement slides.'
            if is_teacher
            else f'School-wide engagement is holding steady at {recent_avg}% ({sign}{delta}% vs earlier classes). Compare decks below to spread high-engagement lesson designs.'
        )

    return {
        'status': status_key,
        'delta': delta,
        'earlier_average': earlier_avg,
        'recent_average': recent_avg,
        'latest_engagement': chronological[-1]['average_engagement'],
        'best_engagement': max(item['average_engagement'] for item in chronological),
        'sessions_analyzed': count,
        'takeaway': takeaway,
        'points': points,
    }


def build_presentation_insights(organization, *, teacher=None, group_by='presentation', search='', subject_id=None):
    group_by = 'title' if group_by == 'title' else 'presentation'
    sessions = _org_presentation_sessions(
        organization,
        teacher=teacher,
        search=search,
        subject_id=subject_id,
    )
    session_ids = [session.pk for session in sessions]
    session_totals, session_slides, alert_maps = _aggregate_session_metrics(session_ids)

    grouped_sessions = defaultdict(list)
    group_titles = {}
    for session in sessions:
        key, title = _group_key_and_title(session, group_by)
        grouped_sessions[key].append(session)
        group_titles.setdefault(key, title)

    results = []
    grand_engaged = 0
    grand_classified = 0
    for key, group_sessions in grouped_sessions.items():
        group_dict, _, group_engaged, group_classified = _build_group_summary(
            key,
            group_by,
            group_titles[key],
            group_sessions,
            session_totals,
            session_slides,
            alert_maps,
        )
        results.append(group_dict)
        grand_engaged += group_engaged
        grand_classified += group_classified

    results.sort(
        key=lambda item: (
            item['average_engagement'] is None,
            -(item['average_engagement'] or 0),
            -item['session_count'],
            item['title'].lower(),
        )
    )

    analyzed = [item for item in results if item['average_engagement'] is not None]
    top_presentation = None
    lowest_presentation = None
    if analyzed:
        top = analyzed[0]
        top_presentation = {
            'key': top['key'],
            'title': top['title'],
            'average_engagement': top['average_engagement'],
            'session_count': top['session_count'],
        }
        if len(analyzed) >= 2:
            low = analyzed[-1]
            lowest_presentation = {
                'key': low['key'],
                'title': low['title'],
                'average_engagement': low['average_engagement'],
                'session_count': low['session_count'],
            }

    subjects_qs = Subject.objects.filter(
        classroom__organization=organization,
        archived_at__isnull=True,
        classroom__archived_at__isnull=True,
    )
    if teacher is not None:
        subjects_qs = subjects_qs.filter(
            Q(teacher=teacher) | Q(sessions__user=teacher)
        ).distinct()
    subjects = list(
        subjects_qs
        .order_by('subject_code', 'subject_name')
        .values('id', 'subject_code', 'subject_name')
    )

    progress = _build_progress_summary(
        sessions,
        session_totals,
        is_teacher=teacher is not None,
    )

    return {
        'scope': 'teacher' if teacher is not None else 'organization',
        'group_by': group_by,
        'summary': {
            'presentations_analyzed': len(analyzed),
            'total_presentations': len(results),
            'total_sessions': len(sessions),
            'overall_average_engagement': engaged_percentage(grand_engaged, grand_classified),
            'top_presentation': top_presentation,
            'lowest_presentation': lowest_presentation,
        },
        'progress': progress,
        'subjects': [
            {
                'id': item['id'],
                'label': f"{item['subject_code']} — {item['subject_name']}",
            }
            for item in subjects
        ],
        'results': results,
    }


def build_presentation_detail(organization, *, teacher=None, group_by='presentation', key=''):
    group_by = 'title' if group_by == 'title' else 'presentation'
    raw_key = (key or '').strip()
    if not raw_key:
        return None

    sessions = _org_presentation_sessions(organization, teacher=teacher)
    if group_by == 'presentation':
        try:
            target_id = int(raw_key)
        except ValueError:
            return None
        matching = [s for s in sessions if s.presentation_id == target_id]
        normalized_key = str(target_id)
    else:
        normalized_key = _normalize_title_key(raw_key)
        matching = [
            s for s in sessions
            if _normalize_title_key(s.presentation.title or s.presentation.file_name) == normalized_key
        ]

    if not matching:
        return None

    session_ids = [s.pk for s in matching]
    session_totals, session_slides, alert_maps = _aggregate_session_metrics(session_ids)
    alerts_by_session, _ = alert_maps
    _, title = _group_key_and_title(matching[0], group_by)

    presentation_summary, slides_summary, _, _ = _build_group_summary(
        normalized_key,
        group_by,
        title,
        matching,
        session_totals,
        session_slides,
        alert_maps,
    )

    session_rows = []
    for session in matching:
        sid = session.pk
        st = session_totals.get(sid)
        classified = st['classified'] if st else 0
        avg_eng = engaged_percentage(st['engaged'], classified) if st else None
        source_type = _classify_source(st['has_pipeline'], st['has_simulator']) if st else 'none'
        session_rows.append({
            'id': sid,
            'session_date': session.session_date.isoformat() if session.session_date else None,
            'started_at': session.started_at.isoformat() if session.started_at else None,
            'ended_at': session.ended_at.isoformat() if session.ended_at else None,
            'status': 'completed' if session.ended_at else 'ongoing',
            'presentation_id': session.presentation_id,
            'presentation_title': session.presentation.title,
            'subject_code': session.subject.subject_code,
            'subject_name': session.subject.subject_name,
            'classroom': session.subject.classroom.room_code,
            'teacher_name': session.user.get_full_name() or session.user.username,
            'average_engagement': avg_eng,
            'total_classified': classified,
            'alerts': alerts_by_session.get(sid, 0),
            'data_source': source_type,
            'data_source_label': DATA_SOURCE_LABELS[source_type],
        })

    return {
        'presentation': presentation_summary,
        'sessions': session_rows,
        'slides': slides_summary,
    }
