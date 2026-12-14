# Deploying Humisense to cPanel

Written from the production `stderr.log` that was removed in PR #37. Every
warning below is one that actually happened on this host, not a generic
checklist. The counts are from that log.

Run `preflight.py` before and after every deploy. It checks the same things
this guide does, in the same order, and refuses to exit 0 when something that
took the site down before is still wrong.

---

## What actually broke in production

| Times in log | Error | Cause |
|---|---|---|
| 102 | `ModuleNotFoundError: No module named 'MySQLdb'` | `DATABASE_URL` used bare `mysql://`, so SQLAlchemy wanted MySQLdb, a C extension that cannot be built on shared hosting |
| 1176 | `(1054) Unknown column 'masterclasses.confirmation_message'` | A model column was added but the MySQL table was never altered. `db.create_all()` creates missing tables only; it never adds columns |
| 134 + 20 | `(2006) MySQL server has gone away` | Idle connections closed by MySQL `wait_timeout`, handed out again by the pool |
| 12 | `(1045) Access denied for user ... (using password: YES)` | Wrong or unquoted password in `.env` |
| 8 | `(2003) Can't connect ... Connection refused` | MySQL down, or wrong host/port |

Three of these are now fixed in code (`config.py` rewrites the URL to
`mysql+pymysql://`, PyMySQL is pinned, the pool is tuned). The 1054 class of
failure is not fixable in code and must be handled at deploy time, which is
why the schema check exists.

---

## 1. Create the Python application

cPanel → **Setup Python App** → Create Application.

| Field | Value |
|---|---|
| Python version | 3.11 or newer |
| Application root | `humisense_web_2.0` |
| Application URL | `humisense.com` |
| Application startup file | `passenger_wsgi.py` |

Do not point the application root at `public_html` itself if you can avoid
it. Keeping code outside the document root is what makes `.env`, `app.py` and
the database unreadable from a browser. If the host forces `public_html`,
`htaccess.example` becomes mandatory, not optional.

## 2. Install dependencies

```bash
source /home/USER/virtualenv/humisense_web_2.0/3.11/bin/activate
cd /home/USER/humisense_web_2.0
pip install --upgrade pip
pip install -r requirements.txt
```

Confirm the driver landed, because its absence is the single most common
cause of a white-screen deploy on this host:

```bash
python -c "import pymysql; print('pymysql', pymysql.VERSION)"
```

## 3. Create the database and user

cPanel → **MySQL Databases**.

- Create a database. cPanel prefixes it, e.g. `humijxhw_humisense`.
- Create a user with a password of 16+ characters, alphanumeric only. Symbols
  such as `@`, `:` and `/` break the connection URL and produce error 1045.
- Add the user to the database with **ALL PRIVILEGES**.

Write the URL down in this exact form:

```
DATABASE_URL=mysql+pymysql://humijxhw_humisense:THE_PASSWORD@localhost/humijxhw_humisense
```

`localhost`, not `127.0.0.1`. cPanel grants access to `user@localhost`; a TCP
connection to `127.0.0.1` is a different grant and is refused with 1045.

## 4. Write `.env`

Put it **above** the web root when the host allows it:

```bash
nano /home/USER/humisense_env        # outside public_html
chmod 600 /home/USER/humisense_env
```

Then set `HUMISENSE_ENV_FILE=/home/USER/humisense_env` in the cPanel Python
app environment variables, or at the top of `passenger_wsgi.py`.

If the file must live in the application root, add this to `.htaccess`:

```apache
<FilesMatch "^\.env">
    Require all denied
</FilesMatch>
```

Minimum contents:

```ini
FLASK_ENV=production
SECRET_KEY=<output of: python -c "import secrets; print(secrets.token_hex(32))">
DATABASE_URL=mysql+pymysql://USER:PASSWORD@localhost/DBNAME

ADMIN_USERNAME=owner
ADMIN_PASSWORD=<12+ characters, not a dictionary word>

MAIL_SERVER=humisense.com
MAIL_PORT=465
MAIL_USE_TLS=True
MAIL_USERNAME=<mailbox>
MAIL_PASSWORD=<mailbox password>

LLM_API_KEY=<key>
```

Generate `SECRET_KEY` fresh for production. Do not copy the development one:
it signs sessions, so anyone holding it can forge an admin cookie.

## 5. Create the schema

**This is the step that prevents error 1054.** Choose one approach and stay
with it.

**If the database is empty**, let the app build it:

```bash
python -c "from app import app; from extensions import db; \
  ctx=app.app_context(); ctx.push(); db.create_all(); print('created')"
```

**If the database already has data**, do not run `create_all` and expect
columns to appear. Compare the models against the live schema first:

```bash
python preflight.py
```

It lists every column that exists in the models but not in the database. Add
them with `ALTER TABLE`, or adopt migrations:

```bash
flask db init        # once, then commit the migrations directory
flask db migrate -m "baseline"
flask db upgrade
```

From then on, every model change needs `flask db migrate` + `flask db upgrade`
before deploying. `create_all` will never do it for you.

## 6. Restart and verify

cPanel → Setup Python App → **Restart**. Passenger caches the imported module,
so editing files without a restart changes nothing.

```bash
python preflight.py            # must exit 0
curl -I https://humisense.com/ # 200, and the CSP header present
```

Check the two security headers are live:

```bash
curl -sI https://humisense.com/ | grep -iE "content-security|x-content-type"
```

## 7. First-run checks

1. Load the homepage. Confirm no 500.
2. Submit the contact form with a real address and confirm the email arrives.
   This is the check that catches a wrong `MAIL_PASSWORD`, which fails
   silently into the log rather than on screen.
3. Log in at `/admin/login`. If the admin account was not created, the
   `ADMIN_*` variables are not reaching the app: confirm `HUMISENSE_ENV_FILE`
   points at the right file and restart.
4. Open Humi and send one message. Without `LLM_API_KEY` it degrades to a
   handoff, which is intended, not a failure.
5. `tail -f stderr.log` while doing all of the above. Any traceback here is
   the deploy failing quietly.

## 8. Lock the deployment down

Copy the rules that apply to your host:

```bash
cp htaccess.example .htaccess
```

Test immediately. Namecheap runs LiteSpeed, which does not implement every
Apache directive; an unsupported one returns **500 for the whole site**.

```bash
curl -sI https://humisense.com/ | head -1     # must be 200
```

If it is 500, delete `.htaccess` and re-add the blocks one at a time. The
dotfile and `.py` denials are the ones worth having.

---

## After the first successful deploy

**Rotate the Gmail App Password** that was committed in `stderr.log`. It is
still in git history. Deleting the file did not remove it. Until it is
rotated, treat that mailbox as compromised.

Then purge it from history:

```bash
pip install git-filter-repo
git filter-repo --path stderr.log --invert-paths
git push --force-with-lease origin main
```

Every collaborator must re-clone afterwards; rewriting history breaks their
local copies.

Finally, confirm the file is not downloadable:

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://humisense.com/.env
curl -s -o /dev/null -w "%{http_code}\n" https://humisense.com/stderr.log
```

Both must be `403` or `404`. A `200` on either means the site is leaking
credentials right now, and the `.htaccess` from step 8 is not active.

---

## Troubleshooting map

| Symptom | Check |
|---|---|
| White screen, nothing in browser | `stderr.log`; almost always a missing dependency |
| `No module named 'MySQLdb'` | `DATABASE_URL` still says `mysql://` and PyMySQL is not installed |
| `Unknown column` | Schema drift. Run `preflight.py`, apply the migration |
| `Access denied ... (using password: YES)` | Password has a symbol that broke the URL, or the user is not granted on `localhost` |
| `MySQL server has gone away` | Pool settings; `pool_pre_ping` and `pool_recycle` in `config.py` |
| 500 only after editing a file | Passenger cached the module; restart the app |
| Site 500 immediately after adding `.htaccess` | Unsupported LiteSpeed directive; remove it |
| Contact form silently does nothing | `MAIL_USERNAME` / `MAIL_PASSWORD`; the error is in `stderr.log` |
| Chatbot replies with a handoff message | `LLM_API_KEY` not set; expected behaviour |
