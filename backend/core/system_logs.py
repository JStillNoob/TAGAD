import csv
import io

from django.db.models import Q
from django.utils import timezone


LOG_CATEGORY_KEYWORDS = (
    ('reports', ('report', 'analytics csv')),
    ('billing', ('billing', 'subscription', 'invoice', 'stripe', 'checkout', 'payment', 'plan')),
    ('sessions', ('classroom session', 'lesson', 'presentation', 'slide', 'continuation')),
    ('classes', (
        'classroom',
        'subject',
        'camera',
        'academic term',
        'schedule',
        'timetable',
        'station',
        'quick setup',
        'weekly slot',
        'makeup',
        'class date',
    )),
    ('auth', ('logged in', 'logged out', 'password', 'login', 'throttled', 'registered')),
    ('accounts', ('profile', 'organization', 'account', 'teacher', 'user', 'admin')),
)
LOG_CATEGORIES = tuple(category for category, _ in LOG_CATEGORY_KEYWORDS) + ('general',)


def _category_q(keywords):
    query = Q()
    for keyword in keywords:
        query |= Q(activity__icontains=keyword)
    return query


def classify_log_activity(activity):
    text = (activity or '').lower()
    for category, keywords in LOG_CATEGORY_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return category
    return 'general'


def filter_logs_by_category(queryset, category):
    earlier = Q()
    for key, keywords in LOG_CATEGORY_KEYWORDS:
        current = _category_q(keywords)
        if key == category:
            return queryset.filter(current).exclude(earlier) if earlier else queryset.filter(current)
        earlier |= current
    return queryset.exclude(earlier)


def _safe_csv_value(value):
    text = str(value or '')
    return f"'{text}" if text.startswith(('=', '+', '-', '@')) else text


def system_logs_csv_content(logs):
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow([
        'Logged At',
        'Category',
        'User',
        'Username',
        'Organization',
        'Activity',
        'IP Address',
    ])
    for log in logs:
        user_name = log.user.get_full_name() or log.user.username
        org_name = log.user.organization.organization_name if log.user.organization else ''
        logged_at = timezone.localtime(log.logged_at).strftime('%Y-%m-%d %H:%M:%S')
        writer.writerow([
            logged_at,
            classify_log_activity(log.activity),
            _safe_csv_value(user_name),
            _safe_csv_value(log.user.username),
            _safe_csv_value(org_name),
            _safe_csv_value(log.activity),
            _safe_csv_value(log.ip_address),
        ])
    return output.getvalue()
