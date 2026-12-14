import os
import secrets
from datetime import timedelta


def _database_uri():
    """Normalise the database URL to a driver SQLAlchemy can load.

    cPanel hands out URLs like mysql://user:pass@localhost/db. SQLAlchemy reads
    the bare mysql:// scheme as MySQLdb, a C extension that is not installable
    on shared hosting without a compiler, which is why production failed with
    "No module named 'MySQLdb'" on every request. PyMySQL is pure Python, so
    point the URL at it. mysqlclient:// is left alone in case a host provides it.
    """
    url = os.environ.get('DATABASE_URL', 'sqlite:///humisense.db')
    if url.startswith('mysql://'):
        url = 'mysql+pymysql://' + url[len('mysql://'):]
    return url


def _env_secret_key():
    """The session signing key, or None when it has not been configured.

    There is deliberately no default. A key committed to the source tree is
    readable by anyone, and a known key lets an attacker forge a signed session
    cookie, which is equivalent to an admin login.
    """
    return os.environ.get('SECRET_KEY') or None


class Config:
    """Base configuration."""
    SECRET_KEY = _env_secret_key()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = _database_uri()
    
    # MySQL closes idle connections after wait_timeout, and shared cPanel MySQL
    # sets it low. pool_pre_ping discards dead connections before they are
    # handed out; pool_recycle retires them before MySQL would. Without both,
    # the first request after a quiet period fails with "MySQL server has gone
    # away" (error 2006). Pool sizing stays small because shared hosting caps
    # concurrent connections per account.
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
        'pool_recycle': 2800,
        'pool_timeout': 30,
        'pool_size': 5,
        'max_overflow': 10,
    }
    
    # Session configuration
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    # Set per environment: Secure would stop the session cookie being stored at
    # all over plain http, which is how the local dev server is reached.
    SESSION_COOKIE_SECURE = False
    
    # Mail configuration - credentials must come from the environment
    MAIL_SERVER = os.environ.get('MAIL_SERVER', 'humisense.com')
    MAIL_PORT = int(os.environ.get('MAIL_PORT', 465))
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'True').lower() == 'true'
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME', '')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD', '')
    
    # Application settings
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max upload
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')

    # X-Forwarded-For is client-written. Only honour it when a proxy that
    # overwrites it sits in front of the app, otherwise a caller can pick its
    # own rate-limit bucket and audit address. See services/client_ip.py.
    TRUST_PROXY_HEADERS = os.environ.get(
        'TRUST_PROXY_HEADERS', 'false').lower() == 'true'

    # --- Humi (AI Business Concierge) -------------------------------------
    # One model, one call per turn. Everything is env-driven so the provider
    # can be swapped without touching code. No key means Humi degrades to a
    # human handoff rather than failing.
    LLM_PROVIDER = os.environ.get('LLM_PROVIDER', 'groq')
    LLM_API_KEY = os.environ.get('LLM_API_KEY', '')
    LLM_MODEL = os.environ.get('LLM_MODEL', 'llama-3.3-70b-versatile')
    LLM_BASE_URL = os.environ.get('LLM_BASE_URL', '')
    LLM_MAX_OUTPUT_TOKENS = int(os.environ.get('LLM_MAX_OUTPUT_TOKENS', 260))
    LLM_BRIEF_MAX_TOKENS = int(os.environ.get('LLM_BRIEF_MAX_TOKENS', 700))
    LLM_TEMPERATURE = float(os.environ.get('LLM_TEMPERATURE', 0.4))
    LLM_TIMEOUT = int(os.environ.get('LLM_TIMEOUT', 25))

    # Set HUMI_ENABLED=false to remove the widget without a code change.
    HUMI_ENABLED = os.environ.get('HUMI_ENABLED', 'true').lower() != 'false'


class DevelopmentConfig(Config):
    """Development configuration."""
    DEBUG = True
    SESSION_COOKIE_SECURE = False
    SQLALCHEMY_ECHO = False
    # Ephemeral so a dev restart simply invalidates old sessions. Values are
    # read as class attributes by Flask, so this must be a literal, not an
    # __init__ side effect.
    SECRET_KEY = _env_secret_key() or secrets.token_hex(32)


class ProductionConfig(Config):
    """Production configuration."""
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    PRODUCTION_GUARD = True


class TestingConfig(Config):
    """Testing configuration."""
    TESTING = True
    SECRET_KEY = 'testing-key-not-used-outside-tests'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    # Default to production so an unset FLASK_ENV cannot quietly run the site
    # in development mode. Local runs set FLASK_ENV=development.
    'default': ProductionConfig
}


def validate_production(app):
    """Refuse to serve traffic with a forgeable session key or debug on."""
    if not app.config.get('PRODUCTION_GUARD'):
        return
    problems = []
    key = app.config.get('SECRET_KEY')
    if not key:
        problems.append('SECRET_KEY is not set')
    elif len(key) < 32:
        problems.append('SECRET_KEY is shorter than 32 characters')
    if app.config.get('DEBUG'):
        problems.append('DEBUG is enabled')
    if problems:
        raise RuntimeError(
            'Refusing to start in production: ' + '; '.join(problems) +
            '. Set these in the environment (or .env) before deploying. '
            'Generate a key with: python -c "import secrets; '
            'print(secrets.token_hex(32))"'
        )


# Features that stop working silently when their configuration is absent. Each
# entry is (label, config key). A missing value is reported once at startup
# rather than surfacing as a failed email or a chatbot that answers nothing.
REQUIRED_IN_PRODUCTION = (
    ('LLM_API_KEY', 'LLM_API_KEY'),
    ('MAIL_USERNAME', 'MAIL_USERNAME'),
    ('MAIL_PASSWORD', 'MAIL_PASSWORD'),
)


def report_missing_config(app):
    """Warn about absent optional configuration without refusing to boot.

    The site serves its public pages without these; only email delivery and
    the Humi chatbot degrade. A hard failure would take the whole site down for
    a missing chatbot key, so this warns instead.
    """
    missing = [
        label for label, key in REQUIRED_IN_PRODUCTION
        if not app.config.get(key)
    ]
    if missing:
        app.logger.warning(
            'Missing configuration: %s. Email delivery or the Humi chatbot '
            'will be unavailable until these are set.', ', '.join(missing))
