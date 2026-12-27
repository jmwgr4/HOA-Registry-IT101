"""Verify settings selection without connecting to a real database."""
import json
import os
import subprocess
import sys
from pathlib import Path
from django.test import SimpleTestCase


class DeploymentSettingsTests(SimpleTestCase):
    def run_settings(self, **overrides):
        # Run in a fresh process so importing production settings cannot affect
        # the SQLite test runner; do not pass any real database credentials.
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(('DJANGO_', 'VERCEL', 'DATABASE_URL'))}
        env.update(DJANGO_SECRET_KEY='synthetic-config-test-secret-not-for-deployment',
                   DATABASE_URL='', DJANGO_REQUIRE_POSTGRES='False',
                   DJANGO_ALLOWED_HOSTS='localhost,127.0.0.1', DJANGO_CSRF_TRUSTED_ORIGINS='')
        env.update(overrides)
        script = """import json
from config import settings as s
print(json.dumps({
    'debug': s.DEBUG, 'hosts': s.ALLOWED_HOSTS, 'origins': s.CSRF_TRUSTED_ORIGINS,
    'database': s.DATABASES['default']['ENGINE'],
    'age': s.DATABASES['default'].get('CONN_MAX_AGE'),
    'ssl': s.DATABASES['default'].get('OPTIONS', {}).get('sslmode'),
    'secure': getattr(s, 'SESSION_COOKIE_SECURE', False),
    'proxy': getattr(s, 'SECURE_PROXY_SSL_HEADER', None),
    'static': str(s.STATIC_ROOT),
}))"""
        return subprocess.run([sys.executable, '-c', script],
                              cwd=Path(__file__).resolve().parent.parent,
                              env=env, capture_output=True, text=True)

    def test_local_sqlite_default(self):
        result = self.run_settings(VERCEL='0', DJANGO_DEBUG='True')
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['database'], 'django.db.backends.sqlite3')
        self.assertTrue(data['debug'])

    def test_vercel_requires_persistent_database(self):
        result = self.run_settings(VERCEL='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DATABASE_URL is required', result.stderr)

    def test_vercel_postgres_secure(self):
        result = self.run_settings(VERCEL='1', DJANGO_DEBUG='True',
                                   VERCEL_URL='synthetic-preview.vercel.app',
                                   DATABASE_URL='postgresql://fake:fake@example.invalid/demo?sslmode=require')
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data['debug'])
        self.assertTrue(data['secure'])
        self.assertEqual(data['database'], 'django.db.backends.postgresql')
        self.assertEqual(data['ssl'], 'require')
        self.assertEqual(data['age'], 0)
        self.assertIn('synthetic-preview.vercel.app', data['hosts'])
        self.assertNotIn('*', data['hosts'])
        self.assertIn('https://synthetic-preview.vercel.app', data['origins'])
        self.assertTrue(data['static'].endswith('staticfiles'))
