import os

os.environ['DEBUG'] = 'False'
os.environ['SECRET_KEY'] = 'test-secret-key'
os.environ.setdefault('ALLOWED_HOSTS', 'testserver,localhost,127.0.0.1')

from .settings import *  # noqa: F401,F403

DEBUG = False
SECRET_KEY = 'test-secret-key'
ALLOWED_HOSTS = ['testserver', 'localhost', '127.0.0.1']
PAYMENT_API_KEYS = []
STRIPE_SECRET_KEY = 'sk_test_placeholder'
STRIPE_WEBHOOK_SECRET = ''
STRIPE_API_VERSION = None

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
