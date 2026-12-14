#!/usr/bin/env python3
"""Check that a Humisense deployment will start before it goes live.

Run this on the cPanel account, inside the application directory, using the
same Python the Passenger app uses:

    /home/USER/virtualenv/humisense/3.11/bin/python preflight.py

Exit code 0 means every blocking check passed. Anything else means the site
will fail on the next request, and the failing check says why.

Every check here corresponds to a failure that actually occurred in
production: a missing MySQL driver, a schema that lagged behind the models, a
database user without the password, and an idle connection killed by MySQL.
"""
import os
import sys

OK = 'ok  '
BAD = 'FAIL'
WARN = 'warn'

results = []


def record(status, name, detail=''):
    results.append((status, name, detail))


def check_python():
    if sys.version_info < (3, 9):
        record(BAD, 'python', 'Python %s is too old; the app needs 3.9+' %
               sys.version.split()[0])
    else:
        record(OK, 'python', sys.version.split()[0])


def check_imports():
    """The exact import that took the site down 102 times in the log."""
    missing = []
    for module in ('flask', 'flask_sqlalchemy', 'flask_wtf', 'flask_login',
                   'flask_migrate', 'wtforms', 'dotenv', 'cryptography'):
        try:
            __import__(module)
        except ImportError:
            missing.append(module)
    if missing:
        record(BAD, 'dependencies',
               'not importable: %s. Run: pip install -r requirements.txt '
               'inside the virtualenv' % ', '.join(missing))
    else:
        record(OK, 'dependencies', 'core packages import')


def check_env_file():
    path = os.environ.get('HUMISENSE_ENV_FILE') or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '.env')
    if not os.path.exists(path):
        record(BAD, 'env file', '%s does not exist' % path)
        return None
    record(OK, 'env file', path)

    from dotenv import load_dotenv
    load_dotenv(path)

    key = os.environ.get('SECRET_KEY', '')
    if len(key) < 32:
        record(BAD, 'SECRET_KEY',
               'missing or shorter than 32 characters; production refuses to '
               'start. Generate: python -c "import secrets; '
               'print(secrets.token_hex(32))"')
    else:
        record(OK, 'SECRET_KEY', 'length %d' % len(key))
    return path


def check_settings():
    if os.environ.get('FLASK_ENV') == 'development':
        record(WARN, 'FLASK_ENV', 'set to development; production should use '
                                  'production or leave it unset')
    else:
        record(OK, 'FLASK_ENV', os.environ.get('FLASK_ENV', 'production (default)'))

    for name in ('ADMIN_USERNAME', 'ADMIN_PASSWORD'):
        if not os.environ.get(name):
            record(WARN, name, 'not set; no admin account will be created')
    if os.environ.get('ADMIN_PASSWORD') and len(os.environ['ADMIN_PASSWORD']) < 12:
        record(BAD, 'ADMIN_PASSWORD', 'shorter than the 12-character minimum')

    for name in ('LLM_API_KEY', 'MAIL_USERNAME', 'MAIL_PASSWORD'):
        if not os.environ.get(name):
            record(WARN, name, 'not set; the Humi chatbot or email will be '
                               'unavailable')


def check_database():
    url = os.environ.get('DATABASE_URL', '')
    if not url:
        record(WARN, 'DATABASE_URL', 'not set; falling back to SQLite in the '
                                     'application directory')
    elif url.startswith('mysql://'):
        # config.py rewrites this to mysql+pymysql:// at import, so it works;
        # spelling it out avoids depending on that rewrite.
        record(WARN, 'DATABASE_URL',
               'bare mysql:// relies on config.py rewriting it to '
               'mysql+pymysql://. Prefer mysql+pymysql:// in .env')
    elif url.startswith('sqlite:'):
        record(OK, 'DATABASE_URL', 'SQLite')
    elif url.startswith('mysql+pymysql://'):
        pass

    if url.startswith(('mysql://', 'mysql+pymysql://')):
        try:
            import pymysql  # noqa: F401
            record(OK, 'PyMySQL', 'driver importable')
        except ImportError:
            record(BAD, 'PyMySQL',
                   'not installed. Run: pip install -r requirements.txt')
            return
    if url.startswith(('mysql://', 'mysql+pymysql://', 'sqlite:')):
        _check_schema(url)


def _check_schema(url):
    """Connect and confirm the schema matches the models.

    create_all() only creates missing tables; it never adds a column. A model
    field added after the table was first created stays absent from the
    database, and every SELECT then fails with "Unknown column" (error 1054),
    which is what filled the production log.
    """
    from sqlalchemy import create_engine, inspect, text
    if url.startswith('mysql://'):
        url = 'mysql+pymysql://' + url[len('mysql://'):]
    try:
        options = {'pool_pre_ping': True}
        if not url.startswith('sqlite'):
            options['connect_args'] = {'connect_timeout': 10}
        engine = create_engine(url, **options)
        with engine.connect() as conn:
            conn.execute(text('SELECT 1'))
    except Exception as exc:
        record(BAD, 'database connect', _tidy(exc))
        return
    record(OK, 'database connect', 'opened and answered SELECT 1')

    try:
        inspector = inspect(engine)
        existing = set(inspector.get_table_names())
    except Exception as exc:
        record(WARN, 'schema', 'could not list tables: %s' % _tidy(exc))
        return

    try:
        from app import app  # noqa: F401  imports the models
        from extensions import db
        with app.app_context():
            model_tables = {t.name: t for t in db.metadata.sorted_tables}
    except Exception as exc:
        record(WARN, 'schema', 'could not load models: %s' % _tidy(exc))
        return

    missing_tables = sorted(set(model_tables) - existing)
    if missing_tables:
        record(WARN, 'schema',
               'tables missing: %s. The app creates them on boot, but run '
               'flask db upgrade first if the schema is versioned.'
               % ', '.join(missing_tables[:6]))

    drifted = []
    for name, table in model_tables.items():
        if name not in existing:
            continue
        actual = {c['name'] for c in inspector.get_columns(name)}
        expected = {c.name for c in table.columns}
        for column in sorted(expected - actual):
            drifted.append('%s.%s' % (name, column))
    if drifted:
        record(BAD, 'schema drift',
               'columns in the models but not the database: %s. Every query '
               'touching these fails with error 1054. Apply the migration or '
               'add the columns.' % ', '.join(drifted[:8]))
    elif not missing_tables:
        record(OK, 'schema', 'every model column exists in the database')


def _tidy(exc):
    """One line, capped, so a driver message does not flood the output.

    SQLAlchemy already omits the password from its messages; this only trims.
    """
    return str(exc).replace('\n', ' ')[:200]


def check_writable():
    for name in ('logs', 'static/uploads', 'instance'):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
        try:
            os.makedirs(path, exist_ok=True)
            probe = os.path.join(path, '.write-test')
            with open(probe, 'w') as handle:
                handle.write('x')
            os.remove(probe)
            record(OK, 'writable %s' % name, path)
        except OSError as exc:
            record(WARN, 'writable %s' % name, '%s: %s' % (path, exc))


def check_public_exposure():
    """A .env inside public_html is downloadable unless the host blocks it."""
    root = os.path.dirname(os.path.abspath(__file__))
    env = os.path.join(root, '.env')
    if os.path.exists(env) and 'public_html' in root:
        record(WARN, '.env location',
               'inside public_html. Move it above the web root and set '
               'HUMISENSE_ENV_FILE, or deploy htaccess.example, which denies '
               'dotfiles.')


def check_app_boots():
    try:
        from passenger_wsgi import application
    except Exception as exc:
        record(BAD, 'app boots', 'import failed: %s: %s'
               % (type(exc).__name__, _tidy(exc)))
        return
    try:
        client = application.test_client()
        response = client.get('/')
    except Exception as exc:
        # A query against a stale schema lands here. Say so plainly instead of
        # echoing a truncated SQL statement.
        message = _tidy(exc)
        hint = ''
        if 'no such column' in message or 'Unknown column' in message:
            hint = (' The database schema lags behind the models; see the '
                    'schema drift check above.')
        record(BAD, 'app boots', '/ raised %s: %s%s'
               % (type(exc).__name__, message[:160], hint))
        return
    if response.status_code == 200:
        record(OK, 'app boots', '/ returned 200')
    else:
        record(BAD, 'app boots', '/ returned %s' % response.status_code)


def main():
    check_python()
    check_imports()
    check_env_file()
    check_settings()
    check_database()
    check_writable()
    check_public_exposure()
    check_app_boots()

    width = max(len(name) for _, name, _ in results)
    for status, name, detail in results:
        print('%-4s  %-*s  %s' % (status, width, name, detail))

    failures = [r for r in results if r[0] == BAD]
    warnings = [r for r in results if r[0] == WARN]
    print()
    print('%d ok, %d warnings, %d blocking failures' %
          (len(results) - len(failures) - len(warnings), len(warnings), len(failures)))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
