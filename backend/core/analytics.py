from collections import defaultdict

from django.db.models import Exists, OuterRef
from django.utils import timezone

from .engagement_pipeline import SIMULATOR_PIPELINE_VERSION
from .models import ClassroomSession, EngagementSummary
from .session_access import meeting_context


CATEGORIES = ('engaged', 'attentive', 'confused', 'bored', 'disengaged')
CONFUSION_THRESHOLD = 15.0
HIGH_CONFUSION_THRESHOLD = 25.0
BOREDOM_THRESHOLD = 25.0
HIGH_BOREDOM_THRESHOLD = 35.0
DISENGAGEMENT_THRESHOLD = 25.0
HIGH_DISENGAGEMENT_THRESHOLD = 35.0
LONG_SLIDE_DURATION_SECONDS = 300
LOW_POSITIVE_FOCUS_THRESHOLD = 50.0
STRONG_POSITIVE_FOCUS_THRESHOLD = 50.0
TREND_CHANGE_THRESHOLD = 3.0
MAX_RECOMMENDATIONS = 4
_SEVERITY_ORDER = {'high': 0, 'medium': 1, 'positive': 2, 'neutral': 3}
_CATEGORY_ORDER = {'confusion': 0, 'disengagement': 1, 'boredom': 2, 'pacing': 3}


def _percentage(count, total):
    return round(count * 100 / total, 1) if total else None


def engaged_percentage(engaged, classified):
    return _percentage(engaged or 0, classified)


def _session_engagement(session):
    counts = defaultdict(int)
    for summary in EngagementSummary.objects.filter(event__session=session):
        classified = 0
        for category in CATEGORIES:
            count = getattr(summary, f'{category}_count')
            counts[category] += count
            classified += count
        counts['total'] += classified
    return engaged_percentage(counts['engaged'], counts['total'])


def _insight(row, field):
    return {
        'slide_number': row['slide_number'],
        'title': row['title'],
        'percentage': row[field],
    }


def _positive_focus(row):
    return round((row['engaged'] or 0) + (row['attentive'] or 0), 1)


def _format_duration(seconds):
    total = max(0, int(seconds or 0))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f'{hours}h {minutes}m' if minutes else f'{hours}h'
    if minutes:
        return f'{minutes}m {secs}s' if secs else f'{minutes}m'
    return f'{secs}s'


def _slide_label(row):
    fallback = f"Slide {row['slide_number']}"
    title = (row['title'] or '').strip()
    if not title or title.lower() == fallback.lower():
        return fallback
    return f'{fallback} ({title})'


def _slide_metric(primary_label, duration_seconds):
    if duration_seconds and duration_seconds > 0:
        return f'{primary_label} · {_format_duration(duration_seconds)}'
    return primary_label


def _recommendation_item(
    *,
    category,
    severity,
    focus_label,
    metric_label,
    summary,
    action,
    row=None,
):
    return {
        'category': category,
        'severity': severity,
        'focus_label': focus_label,
        'slide_number': row['slide_number'] if row is not None else None,
        'slide_title': row['title'] if row is not None else None,
        'metric_label': metric_label,
        'summary': summary,
        'action': action,
    }


def _build_recommendations(data_rows, engagement_change=None):
    issue_items = []
    flagged_slide_numbers = set()

    confused = max(data_rows, key=lambda row: (row['confused'], -row['slide_number']))
    if confused['confused'] >= CONFUSION_THRESHOLD:
        flagged_slide_numbers.add(confused['slide_number'])
        issue_items.append(_recommendation_item(
            category='confusion',
            severity='high' if confused['confused'] >= HIGH_CONFUSION_THRESHOLD else 'medium',
            focus_label='Clarify concept',
            row=confused,
            metric_label=_slide_metric(
                f"{confused['confused']}% confused",
                confused['duration_seconds'],
            ),
            summary=f"{_slide_label(confused)} had {confused['confused']}% confusion.",
            action=(
                'Break the concept into a step-by-step worked example '
                'and pause for a quick comprehension check.'
            ),
        ))

    disengaged = max(data_rows, key=lambda row: (row['disengaged'], -row['slide_number']))
    if disengaged['disengaged'] >= DISENGAGEMENT_THRESHOLD:
        flagged_slide_numbers.add(disengaged['slide_number'])
        issue_items.append(_recommendation_item(
            category='disengagement',
            severity='high' if disengaged['disengaged'] >= HIGH_DISENGAGEMENT_THRESHOLD else 'medium',
            focus_label='Reset attention',
            row=disengaged,
            metric_label=_slide_metric(
                f"{disengaged['disengaged']}% disengaged",
                disengaged['duration_seconds'],
            ),
            summary=f"{_slide_label(disengaged)} reached {disengaged['disengaged']}% disengagement.",
            action=(
                'Add an attention reset such as a quick poll, '
                'cold-call question, or 2-minute pair activity.'
            ),
        ))

    bored = max(data_rows, key=lambda row: (row['bored'], -row['slide_number']))
    if bored['bored'] >= BOREDOM_THRESHOLD:
        flagged_slide_numbers.add(bored['slide_number'])
        issue_items.append(_recommendation_item(
            category='boredom',
            severity='high' if bored['bored'] >= HIGH_BOREDOM_THRESHOLD else 'medium',
            focus_label='Tighten pacing',
            row=bored,
            metric_label=_slide_metric(
                f"{bored['bored']}% bored",
                bored['duration_seconds'],
            ),
            summary=f"{_slide_label(bored)} showed {bored['bored']}% boredom.",
            action=(
                'Tighten pacing, trim dense bullet points, '
                'or connect the topic to a real-world example.'
            ),
        ))

    pacing_candidates = [
        row for row in data_rows
        if row['duration_seconds'] >= LONG_SLIDE_DURATION_SECONDS
        and _positive_focus(row) < LOW_POSITIVE_FOCUS_THRESHOLD
    ]
    if pacing_candidates:
        unflagged_pacing = [
            row for row in pacing_candidates
            if row['slide_number'] not in flagged_slide_numbers
        ]
        pacing_pool = unflagged_pacing or pacing_candidates
        pacing = max(
            pacing_pool,
            key=lambda row: (row['duration_seconds'], -_positive_focus(row), -row['slide_number']),
        )
        focus = _positive_focus(pacing)
        flagged_slide_numbers.add(pacing['slide_number'])
        issue_items.append(_recommendation_item(
            category='pacing',
            severity='medium',
            focus_label='Split slide',
            row=pacing,
            metric_label=f"{_format_duration(pacing['duration_seconds'])} · {focus}% positive focus",
            summary=(
                f"{_slide_label(pacing)} ran for {_format_duration(pacing['duration_seconds'])} "
                f"with {focus}% positive focus."
            ),
            action='Split the slide into shorter segments or add a midpoint comprehension check.',
        ))

    issue_items.sort(
        key=lambda item: (
            _SEVERITY_ORDER[item['severity']],
            _CATEGORY_ORDER[item['category']],
        ),
    )

    unflagged_slides = [
        row for row in data_rows
        if row['slide_number'] not in flagged_slide_numbers
    ]
    strength_item = None
    if unflagged_slides:
        strongest = max(
            unflagged_slides,
            key=lambda row: (_positive_focus(row), row['engaged'], -row['slide_number']),
        )
        strongest_focus = _positive_focus(strongest)
        if strongest_focus >= STRONG_POSITIVE_FOCUS_THRESHOLD:
            strength_item = _recommendation_item(
                category='strength',
                severity='positive',
                focus_label='Keep doing',
                row=strongest,
                metric_label=f'{strongest_focus}% positive focus',
                summary=f"{_slide_label(strongest)} achieved {strongest_focus}% positive focus.",
                action='Reuse this delivery style on lower-scoring slides in the next session.',
            )

    trend_item = None
    if engagement_change is not None:
        if engagement_change >= TREND_CHANGE_THRESHOLD:
            trend_item = _recommendation_item(
                category='trend',
                severity='positive',
                focus_label='Session trend',
                metric_label=f'+{engagement_change}% vs previous session',
                summary=(
                    f'Overall engagement improved by {engagement_change}% '
                    'compared with the previous session.'
                ),
                action='Keep the teaching adjustments you applied and reuse them in upcoming classes.',
            )
        elif engagement_change <= -TREND_CHANGE_THRESHOLD:
            trend_item = _recommendation_item(
                category='trend',
                severity='medium',
                focus_label='Session trend',
                metric_label=f'{engagement_change}% vs previous session',
                summary=(
                    f'Overall engagement dipped by {abs(engagement_change)}% '
                    'compared with the previous session.'
                ),
                action=(
                    'Prioritize the flagged slides above and add earlier interactive check-ins next session.'
                    if issue_items
                    else 'Review what made the previous session more interactive and bring back those checkpoints.'
                ),
            )
        else:
            sign = '+' if engagement_change > 0 else ''
            trend_item = _recommendation_item(
                category='trend',
                severity='neutral',
                focus_label='Session trend',
                metric_label=f'{sign}{engagement_change}% vs previous session',
                summary=(
                    f'Overall engagement remained steady ({sign}{engagement_change}%) '
                    'compared with the previous session.'
                ),
                action=(
                    'Target one flagged slide with an interactive prompt next session to test whether engagement rises.'
                    if issue_items
                    else 'Keep your current delivery structure and test one new interactive check-in next session.'
                ),
            )

    if issue_items:
        selected = list(issue_items)
    else:
        selected = [
            _recommendation_item(
                category='steady',
                severity='positive',
                focus_label='Maintain pace',
                metric_label='All slides within target range',
                summary='No slide crossed confusion, boredom, disengagement, or pacing warning thresholds.',
                action='Maintain your current delivery pace and keep using active check-ins in the next session.',
            ),
        ]

    context_items = []
    if trend_item is not None and trend_item['severity'] == 'medium':
        context_items.append(trend_item)
        if strength_item is not None:
            context_items.append(strength_item)
    else:
        if strength_item is not None:
            context_items.append(strength_item)
        if trend_item is not None:
            context_items.append(trend_item)

    if len(selected) >= MAX_RECOMMENDATIONS:
        if context_items:
            selected = selected[:MAX_RECOMMENDATIONS - 1] + [context_items[0]]
        else:
            selected = selected[:MAX_RECOMMENDATIONS]
    else:
        for item in context_items:
            if len(selected) >= MAX_RECOMMENDATIONS:
                break
            selected.append(item)

    return selected


def _data_source(pipeline_versions):
    versions = sorted(set(pipeline_versions))
    if not versions:
        source_type = 'none'
        label = 'No engagement source'
        notice = 'No engagement summaries were submitted.'
    elif versions == [SIMULATOR_PIPELINE_VERSION]:
        source_type = 'simulator'
        label = 'Development simulation'
        notice = 'Development simulation — not official classroom analytics.'
    elif SIMULATOR_PIPELINE_VERSION in versions:
        source_type = 'mixed'
        label = 'Mixed sources (legacy session)'
        notice = 'Mixed simulator and pipeline results — not official analytics.'
    else:
        source_type = 'pipeline'
        label = 'Pipeline results'
        notice = 'Official pipeline analytics.'
    return {
        'type': source_type,
        'label': label,
        'pipeline_versions': versions,
        'official': source_type == 'pipeline',
        'notice': notice,
    }


def session_data_source(session):
    versions = EngagementSummary.objects.filter(
        event__session=session,
    ).values_list('pipeline_version', flat=True).distinct()
    return _data_source(versions)


def previous_compatible_session(session, queryset=None):
    source_type = session_data_source(session)['type']
    if source_type not in {'pipeline', 'simulator'}:
        return None

    summaries = EngagementSummary.objects.filter(event__session_id=OuterRef('pk'))
    candidates = (
        queryset if queryset is not None else ClassroomSession.objects.all()
    ).filter(
        subject=session.subject,
        started_at__lt=session.started_at,
    ).annotate(
        has_simulator=Exists(
            summaries.filter(pipeline_version=SIMULATOR_PIPELINE_VERSION),
        ),
        has_pipeline=Exists(
            summaries.exclude(pipeline_version=SIMULATOR_PIPELINE_VERSION),
        ),
    )
    if source_type == 'simulator':
        candidates = candidates.filter(has_simulator=True, has_pipeline=False)
    else:
        candidates = candidates.filter(has_simulator=False, has_pipeline=True)
    return candidates.order_by('-started_at', '-pk').first()


def _data_quality(*, source_type, monitoring_windows, coverage, confidence):
    if source_type == 'mixed':
        level = 'insufficient'
        explanation = 'Mixed simulator and pipeline results cannot be treated as official evidence.'
    elif monitoring_windows < 5:
        level = 'insufficient'
        window_word = 'window was' if monitoring_windows == 1 else 'windows were'
        explanation = f'Only {monitoring_windows} monitoring {window_word} recorded; at least 5 are required.'
    elif coverage is None or coverage < 50:
        level = 'insufficient'
        explanation = 'Less than 50% of detected samples were classified.'
    elif monitoring_windows >= 20 and coverage >= 75 and confidence is not None and confidence >= 70:
        level = 'good'
        explanation = 'Evidence volume, classification coverage, and confidence meet the pilot thresholds.'
    else:
        level = 'limited'
        explanation = 'Usable evidence is available, but one or more good-quality thresholds were not met.'
    return {
        'level': level,
        'label': level.title(),
        'explanation': explanation,
    }


def build_session_analytics(session, previous_session=None):
    events = list(
        session.slide_events.select_related('slide')
        .prefetch_related('summaries')
        .order_by('entered_at', 'pk')
    )
    effective_end = session.ended_at or timezone.now()
    rows = {}
    overall_counts = defaultdict(int)
    confidence_weighted_total = 0.0
    students_detected = 0
    total_detections = 0
    unclassified_detections = 0
    pipeline_versions = set()
    monitoring_windows = 0

    for index, event in enumerate(events):
        boundary = events[index + 1].entered_at if index + 1 < len(events) else effective_end
        visit_start = max(session.started_at, event.entered_at)
        visit_end = min(boundary, effective_end)
        duration = max(0, round((visit_end - visit_start).total_seconds()))
        row = rows.setdefault(event.slide_id, {
            'slide_id': event.slide_id,
            'slide_number': event.slide.slide_number,
            'title': event.slide.slide_title or f'Slide {event.slide.slide_number}',
            'entered_at': event.entered_at,
            'duration_seconds': 0,
            'counts': defaultdict(int),
            'total': 0,
            'unclassified': 0,
            'detected': 0,
            'confidence_weighted_total': 0.0,
        })
        row['duration_seconds'] += duration

        for summary in event.summaries.all():
            monitoring_windows += 1
            pipeline_versions.add(summary.pipeline_version)
            classified = 0
            for category in CATEGORIES:
                count = getattr(summary, f'{category}_count')
                row['counts'][category] += count
                overall_counts[category] += count
                classified += count
            row['total'] += classified
            overall_counts['total'] += classified
            row['unclassified'] += summary.unclassified_count
            total_detections += summary.total_detected
            unclassified_detections += summary.unclassified_count
            row['detected'] = max(row['detected'], summary.total_detected)
            students_detected = max(students_detected, summary.total_detected)
            weighted_confidence = float(summary.average_confidence) * classified
            row['confidence_weighted_total'] += weighted_confidence
            confidence_weighted_total += weighted_confidence

    slides = []
    for row in sorted(rows.values(), key=lambda item: item['slide_number']):
        total = row.pop('total')
        counts = row.pop('counts')
        weighted_confidence = row.pop('confidence_weighted_total')
        row['entered_at'] = row['entered_at'].isoformat()
        row['has_data'] = bool(total)
        row['average_confidence'] = round(weighted_confidence / total, 1) if total else None
        for category in CATEGORIES:
            row[category] = _percentage(counts[category], total)
        slides.append(row)

    classified_detections = overall_counts['total']
    average_engagement = engaged_percentage(overall_counts['engaged'], classified_detections)
    average_confidence = (
        round(confidence_weighted_total / classified_detections, 1)
        if classified_detections else None
    )
    classification_coverage = _percentage(classified_detections, total_detections)
    data_source = _data_source(pipeline_versions)
    data_quality = _data_quality(
        source_type=data_source['type'],
        monitoring_windows=monitoring_windows,
        coverage=classification_coverage,
        confidence=average_confidence,
    )
    previous_engagement = None
    comparison_session_id = None
    if previous_session and data_source['type'] in {'pipeline', 'simulator'}:
        previous_source = session_data_source(previous_session)
        if previous_source['type'] == data_source['type']:
            previous_engagement = _session_engagement(previous_session)
            comparison_session_id = previous_session.pk
    engagement_change = (
        round(average_engagement - previous_engagement, 1)
        if average_engagement is not None and previous_engagement is not None
        else None
    )
    duration_seconds = max(0, round((effective_end - session.started_at).total_seconds()))
    data_rows = [row for row in slides if row['has_data']]
    insights = None
    if data_rows and data_quality['level'] != 'insufficient':
        highest = max(data_rows, key=lambda row: row['engaged'])
        confused = max(data_rows, key=lambda row: row['confused'])
        disengaged = max(data_rows, key=lambda row: row['disengaged'])
        recommendations = _build_recommendations(
            data_rows,
            engagement_change=engagement_change,
        )
        lead = recommendations[0]
        insights = {
            'highest_engagement': _insight(highest, 'engaged'),
            'most_confusion': _insight(confused, 'confused'),
            'most_disengaged': _insight(disengaged, 'disengaged'),
            'recommendation': f"{lead['summary']} {lead['action']}",
            'recommendations': recommendations,
        }

    return {
        'session': {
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
            'duration_seconds': duration_seconds,
            'slides_covered': len(slides),
        },
        'has_data': bool(classified_detections),
        'data_source': data_source,
        'data_quality': data_quality,
        'summary': {
            'students_detected': students_detected,
            'total_detections': total_detections,
            'classified_detections': classified_detections,
            'unclassified_detections': unclassified_detections,
            'monitoring_windows': monitoring_windows,
            'classification_coverage': classification_coverage,
            'average_engagement': average_engagement,
            'average_confidence': average_confidence,
            'engagement_change': engagement_change,
            'comparison_session_id': comparison_session_id,
        },
        'distribution': {
            category: _percentage(overall_counts[category], classified_detections) or 0
            for category in CATEGORIES
        },
        'insights': insights,
        'slides': slides,
    }
