import json
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from core.models import Organization, User


class _FakeHttpResponse:
    def __init__(self, payload):
        self._stream = BytesIO(json.dumps(payload).encode('utf-8'))

    def read(self):
        return self._stream.read()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TurnstileAuthTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.org = Organization.objects.create(
            organization_name='Turnstile Academy',
            organization_code='TURN01',
        )
        self.teacher = User.objects.create_user(
            username='turnstile.teacher',
            email='turnstile.teacher@example.com',
            password='StrongPassword!42',
            first_name='Taylor',
            last_name='Teacher',
            role=User.Role.TEACHER,
            organization=self.org,
        )

    def test_csrf_returns_empty_site_key_when_unconfigured(self):
        response = self.client.get('/api/auth/csrf/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['turnstile_site_key'], '')

    @override_settings(
        CLOUDFLARE_TURNSTILE_SITE_KEY='0x4AAAAAA_test_site_key',
        CLOUDFLARE_TURNSTILE_SECRET_KEY='0x4AAAAAA_test_secret_key',
    )
    def test_csrf_exposes_site_key_when_both_keys_configured(self):
        response = self.client.get('/api/auth/csrf/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['turnstile_site_key'], '0x4AAAAAA_test_site_key')

    @override_settings(
        CLOUDFLARE_TURNSTILE_SITE_KEY='0x4AAAAAA_test_site_key',
        CLOUDFLARE_TURNSTILE_SECRET_KEY='',
    )
    def test_csrf_hides_site_key_if_secret_key_missing(self):
        response = self.client.get('/api/auth/csrf/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['turnstile_site_key'], '')

    @override_settings(
        CLOUDFLARE_TURNSTILE_SITE_KEY='0x4AAAAAA_test_site_key',
        CLOUDFLARE_TURNSTILE_SECRET_KEY='0x4AAAAAA_test_secret_key',
    )
    def test_login_requires_valid_turnstile_token_when_enabled(self):
        missing = self.client.post('/api/auth/login/', {
            'identity': self.teacher.username,
            'password': 'StrongPassword!42',
        }, format='json')
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('human verification', missing.data['detail'].lower())

        with patch('core.turnstile.urlopen', return_value=_FakeHttpResponse({'success': False})):
            rejected = self.client.post('/api/auth/login/', {
                'identity': self.teacher.username,
                'password': 'StrongPassword!42',
                'turnstile_token': 'bad-token',
            }, format='json')
        self.assertEqual(rejected.status_code, status.HTTP_400_BAD_REQUEST)

        with patch('core.turnstile.urlopen', side_effect=URLError('network down')):
            network_fail = self.client.post('/api/auth/login/', {
                'identity': self.teacher.username,
                'password': 'StrongPassword!42',
                'turnstile_token': 'any-token',
            }, format='json')
        self.assertEqual(network_fail.status_code, status.HTTP_400_BAD_REQUEST)

        with patch('core.turnstile.urlopen', return_value=_FakeHttpResponse({'success': True})):
            ok = self.client.post('/api/auth/login/', {
                'identity': self.teacher.username,
                'password': 'StrongPassword!42',
                'turnstile_token': 'valid-token',
            }, format='json')
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertEqual(ok.data['username'], self.teacher.username)

    @override_settings(
        CLOUDFLARE_TURNSTILE_SITE_KEY='0x4AAAAAA_test_site_key',
        CLOUDFLARE_TURNSTILE_SECRET_KEY='0x4AAAAAA_test_secret_key',
    )
    def test_register_and_password_reset_enforce_turnstile_when_enabled(self):
        register_payload = {
            'first_name': 'Alex',
            'last_name': 'Cruz',
            'username': 'alex.cruz.turnstile',
            'email': 'alex.cruz.turnstile@example.com',
            'organization_code': self.org.organization_code,
            'password': 'UniquePassword!987',
            'password_confirmation': 'UniquePassword!987',
        }
        reg_missing = self.client.post('/api/auth/register/', register_payload, format='json')
        self.assertEqual(reg_missing.status_code, status.HTTP_400_BAD_REQUEST)

        with patch('core.turnstile.urlopen', return_value=_FakeHttpResponse({'success': True})):
            reg_ok = self.client.post('/api/auth/register/', {
                **register_payload,
                'turnstile_token': 'valid-reg-token',
            }, format='json')
        self.assertEqual(reg_ok.status_code, status.HTTP_201_CREATED)

        reset_missing = self.client.post('/api/auth/password-reset/request/', {
            'email': self.teacher.email,
        }, format='json')
        self.assertEqual(reset_missing.status_code, status.HTTP_400_BAD_REQUEST)

        with patch('core.turnstile.urlopen', return_value=_FakeHttpResponse({'success': True})):
            reset_ok = self.client.post('/api/auth/password-reset/request/', {
                'email': self.teacher.email,
                'turnstile_token': 'valid-reset-token',
            }, format='json')
        self.assertEqual(reset_ok.status_code, status.HTTP_200_OK)
