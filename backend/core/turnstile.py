import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings


MISSING_TOKEN_MESSAGE = 'Please complete the human verification check.'
FAILED_VERIFICATION_MESSAGE = 'Human verification failed or expired. Please try again.'


def turnstile_enabled():
    site_key = getattr(settings, 'CLOUDFLARE_TURNSTILE_SITE_KEY', '').strip()
    secret_key = getattr(settings, 'CLOUDFLARE_TURNSTILE_SECRET_KEY', '').strip()
    return bool(site_key and secret_key)


def turnstile_site_key():
    if not turnstile_enabled():
        return ''
    return getattr(settings, 'CLOUDFLARE_TURNSTILE_SITE_KEY', '').strip()


def verify_turnstile_token(token, remote_ip=None):
    """Verify a Cloudflare Turnstile token when Turnstile is configured.

    Returns (is_valid, error_message).
    """
    if not turnstile_enabled():
        return True, ''

    cleaned_token = token.strip() if isinstance(token, str) else ''
    if not cleaned_token:
        return False, MISSING_TOKEN_MESSAGE

    payload = {
        'secret': getattr(settings, 'CLOUDFLARE_TURNSTILE_SECRET_KEY', '').strip(),
        'response': cleaned_token,
    }
    if remote_ip:
        payload['remoteip'] = str(remote_ip)

    verify_url = getattr(
        settings,
        'CLOUDFLARE_TURNSTILE_VERIFY_URL',
        'https://challenges.cloudflare.com/turnstile/v0/siteverify',
    )
    timeout = max(1, int(getattr(settings, 'CLOUDFLARE_TURNSTILE_TIMEOUT_SECONDS', 5)))

    request = Request(
        verify_url,
        data=urlencode(payload).encode('utf-8'),
        headers={
            'Content-Type': 'application/x-www-form-urlencoded',
            'Accept': 'application/json',
            'User-Agent': 'TAGAD-Auth/1.0',
        },
        method='POST',
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, ValueError, OSError):
        return False, FAILED_VERIFICATION_MESSAGE

    if isinstance(data, dict) and data.get('success') is True:
        return True, ''
    return False, FAILED_VERIFICATION_MESSAGE
