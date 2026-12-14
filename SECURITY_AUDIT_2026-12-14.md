# HUMISENSE — Cybersecurity Audit & Security Hardening Assessment (Phase 1, Read-Only)

**Date:** 2026-12-14
**Target:** https://humisense.com (LiteSpeed / cPanel / Passenger / Flask)
**Mode:** Read-only. No project file was modified, created, deleted, renamed, chmod-ed, committed or deployed.
**Standards referenced:** OWASP Top 10, OWASP ASVS L2, OWASP API Security Top 10, CWE Top 25, CIS principles.
**No certifications are claimed.** This is an assessment, not an attestation.

---

## 0. Scope, method and limits

Performed:
- Full source review of the repository (`app.py`, `config.py`, `models.py`, `forms.py`, `extensions.py`, `seo.py`, `preflight.py`, `services/**`, `templates/**`).
- Git/GitHub posture via the GitHub REST API (read-only).
- Secret pattern scanning across all 189 tracked files and all 4 commit trees.
- Safe unauthenticated HTTP GET/HEAD probes of the live site (status, content-type, size only; no sensitive file bodies were retrieved or printed).
- TLS inspection, redirect checks, light TCP reachability checks (no authentication attempted).
- Dependency audit with `pip-audit` (isolated `/tmp` venv, project untouched) and an OSV cross-check.

**Could not be directly verified (assessed indirectly or requires host access):**
- Actual filesystem permissions (`700/600/755`) and ownership.
- The live `.htaccess` contents (only `htaccess.example` in the repo).
- Passenger/`Setup Python App` configuration and the exact document root.
- MySQL user grants and remote-access settings (port 3306 is closed externally).
- The exact Werkzeug version installed in the production virtualenv.
- cPanel account-level settings, FTP configuration, mail configuration.

---

## A. Executive summary

The application code is, on the whole, **well-hardened for shared hosting**. CSRF is enforced globally, the session cookie is `Secure; HttpOnly; SameSite=Lax`, HSTS and a meaningful CSP are sent, HTTPS and `www` redirects work, secrets are environment-driven with no defaults, the legacy `admin/admin123` account is actively disabled, uploads are validated by magic bytes, and the Humi AI has no tools, no file access and session-bound conversations.

The serious risks are **not in the Flask logic** — they are in **what is publicly reachable around it**:

1. **The GitHub repository configured as `origin` is PUBLIC.** It contains the full application source, the admin route map, a very detailed `AGENTS.md` describing the security design and known gaps, `DEPLOYMENT.md` (cPanel account/database name and app path), the database schema and `deploy.sh`. No credentials or customer PII were found in it, but this is a direct source-code and internal-documentation disclosure. **(CRITICAL)**
2. **The Flask application root is inside the web root** (`public_html/humisense/`), and the server only blocks certain extensions. `.py/.pyc/.sh/.sql/.db/.log/.env/.git` are correctly `403`, but **`.html`, `.json` and `.txt` files are served**. This makes every **Jinja template — including all admin templates — publicly downloadable** (e.g. `/humisense/templates/admin/leads.html` returns `200`, 18,033 bytes). **(HIGH)**
3. **No `.gitignore` exists.** `.env`, the SQLite file, `logs/` and backups are not excluded. Nothing secret is tracked today, but a single `git add .` from a configured workstation would publish credentials. **(HIGH, latent)**
4. Medium-severity application issues: unescaped user input in notification/confirmation **emails** (HTML injection), inconsistent `X-Forwarded-For` trust that lets an attacker **poison the security audit log**, a weak admin password policy (6 chars, no MFA), a 7-day admin session with no idle timeout, and an **unauthenticated masterclass registration endpoint with no rate limit** that sends email (spam/SMTP-abuse vector).

**No customer data exposure was found.** The exposed JSON (`data/*.json`) is marketing content and contains no emails or phone numbers. The database (MySQL, `localhost`-only, port 3306 closed) and `.env` are not downloadable.

**Nothing was changed.** Integrity is confirmed in Section 20.

---

## B. GitHub security

| Item | Evidence | Assessment |
|---|---|---|
| Visibility | API `private:false`, `visibility:"public"` | **Public — CRITICAL** |
| Owner/collaborators | Only `humi-design` (admin); no other collaborators | Acceptable, but broad single-owner admin |
| Branch protection | API returned `403 Resource not accessible` | Likely **none configured** (confirm in UI) |
| Commits | 4, all `2026-12-14` (`Initial commit` + 3 × `Add files via upload`) | Fresh snapshot; no historical secret commits |
| Tracked files | 189 | Full source + internal docs |
| `.env` in any commit | None (all 4 trees checked) | **Good** |
| `.gitignore` | Absent on disk and untracked | **Finding F-04** |
| `__pycache__/*.pyc` | 9 `.pyc` tracked | Finding F-19 |
| Actions workflows | `total_count: 0` | No CI supply-chain risk |
| Pages / webhooks / releases / deploy keys | Pages `404`; hooks `[]`; releases `[]`; keys `403` | Nothing auto-published |
| Secret scanning / Dependabot | Not enabled / `403` | Enable secret scanning |
| Sensitive files in repo | `DEPLOYMENT.md` (cPanel account+DB name, app path), `database_schema.sql`, `deploy.sh`, `AGENTS.md`, `*_AUDIT.md` | Findings F-01, F-20, F-21 |

Note: the repository was created at `2026-12-14T14:12:37Z`, minutes before this session. It may be an audit snapshot rather than the long-lived production backup. **Confirm which repository is the real backup and whether it is intentionally public.** If it is the real backup, make it private immediately.

No secret values were found. `DEPLOYMENT.md` uses `THE_PASSWORD` as a placeholder; only the cPanel account/database **name** is real.

---

## C. cPanel / directory structure

| Item | Finding | Evidence |
|---|---|---|
| Document root | `public_html/` | `/.env` → 403, `/wp-admin/` handled by host |
| Application root | `public_html/humisense/` | `/humisense/app.py` → **403** (file exists, blocked) while `/app.py` → **404** (does not exist) |
| Static root | `/humisense/static/` → served (`/static/css/humi.css` 200) | Live |
| Uploads | `/humisense/static/uploads/` → directory `404` (listing off); files individually `200` | Live |
| Logs | `/humisense/logs/` → `404`; `/humisense/logs/security.log` → `403` | Live |
| Database | MySQL via `DATABASE_URL`; port 3306 **closed externally** | TCP check + `DEPLOYMENT.md` |
| Backups | No `.zip/.tar/.gz/.sql/.bak` reachable (`404`) | Live |

**Assessment:** the sensitive-directory placement is acceptable **only because** the server currently blocks dotfiles, `.py`, `.pyc`, `.sh`, `.sql`, `.db`, `.log`. The arrangement is fragile: the app tree sits in the web root, so protection depends entirely on an extension-denylist that already has gaps (`.html`, `.json`, `.txt`). Moving the app root above `public_html` (Passenger supports an arbitrary startup file path) is the durable fix; see F-03.

Directory listing is disabled (all directories return `404`).

---

## D. Public web exposure (confirmed, unauthenticated)

### Blocked correctly (evidence)

| Path | Result |
|---|---|
| `/.env`, `/.env.production`, `/.env.local`, `/.env.bak`, `/.ENV`, `/%2eenv`, `/.env.` | `403` ("Forbidden") |
| `/.git`, `/.git/config`, `/.git/HEAD`, `/.gitignore` | `403` (`.gitignore` `404`) |
| `/.htaccess`, `/.htpasswd` | `403` |
| `/humisense/app.py`, `config.py`, `passenger_wsgi.py`, `preflight.py`, `deploy.sh` | `403` |
| `/humisense/__pycache__/app.cpython-39.pyc` | `403` |
| `/humisense/database_schema.sql` | `403` |
| `/humisense/instance/humisense.db`, `/humisense/humisense.db` | `403` |
| `/humisense/logs/security.log` | `403` |
| `/.env%00.txt` | `400` (null byte rejected) |
| `/static/../app.py`, encoded traversal variants | `404` |
| `/humisense/templates/`, `/humisense/data/`, `/humisense/static/uploads/` (directories) | `404` (no listing) |
| `/backup.zip`, `/site.zip`, `/backup.sql`, `/database.sql`, `/stderr.log` | `404` |

### **Served publicly — findings**

| Path | Status | Type | Size |
|---|---|---|---|
| `/humisense/templates/base.html` | **200** | text/html | 8,465 |
| `/humisense/templates/404.html` / `500.html` | **200** | text/html | 1,683 / 492 |
| `/humisense/templates/admin/base.html` | **200** | text/html | 10,223 |
| `/humisense/templates/admin/login.html` | **200** | text/html | 3,778 |
| `/humisense/templates/admin/leads.html` | **200** | text/html | 18,033 |
| `/humisense/templates/admin/settings.html` | **200** | text/html | 10,517 |
| `/humisense/templates/admin/humi_conversation.html` | **200** | text/html | 6,284 |
| `/humisense/data/services.json` | **200** | application/json | 11,439 |
| `/humisense/data/products.json` | **200** | application/json | 9,810 |
| `/humisense/data/courses.json` | **200** | application/json | 33,900 |
| `/humisense/data/research.json` | **200** | application/json | 2,492 |
| `/humisense/data/team.json` | **200** | application/json | 2 (`[]`) |
| `/humisense/requirements.txt` | **200** | text/plain | 206 |
| `/humisense/maintenance.html` | **200** | text/html | 2,412 |
| `/humisense/maintenance_old.html` | **200** | text/html | 4,834 |
| `/humisense/tmp/restart.txt` | **200** | text/plain | 0 |
| `/humisense/robots.txt` | **200** | text/plain | 40 (stray `<meta>` file) |
| `/humisense/LICENSE` | **200** | — | 1,068 |

`data/*.json` was scanned: **no emails, no phone numbers, no customer records** — it is public marketing content. The template exposure is the material issue.

### Other live observations

- `404`/`500` pages leak **no** traceback, path, SQL or secret (verified by pattern grep).
- `GET /api/humi/message` → `405`; `POST` without CSRF → `400 "The CSRF token is missing."`
- `POST /api/contact` empty body → `400` (CSRF), no record created.
- `/wp-admin/` → `200`, 745-byte **anti-bot interstitial** ("Checking your browser…", `Cache-Control: no-store`). This is host WAF behaviour, not WordPress.
- `/server-status` → `403`.

---

## E. Environment and secrets

| Check | Result |
|---|---|
| `.env` outside web root supported | Yes — `HUMISENSE_ENV_FILE` honoured in `passenger_wsgi.py`, `app.py`, `preflight.py` |
| `.env` downloadable | No (`403` at root and under `/humisense/`) |
| Secrets hardcoded | No. `SECRET_KEY` has no default; mail/LLM keys read from env |
| `SECRET_KEY` strength enforced | Yes — production refuses to boot if missing or `<32` chars (`validate_production`) |
| Secrets in frontend JS | None found (no high-signal patterns) |
| Secrets in logs | No key/password logging found; **recipient emails are logged** (F-17) |
| Dev/prod separation | Yes — `DevelopmentConfig` / `ProductionConfig` / `TestingConfig`; default is production |
| Secrets in git history | **None** across all 4 commits |
| Secrets at rest | SMTP password encrypted with Fernet derived from `SECRET_KEY` (`services/secret_store.py`) |
| Admin UI secret handling | SMTP password rendered as `********`; never echoed back |

**Caveat on `secret_store`:** encryption is keyed off `SECRET_KEY`. Rotating `SECRET_KEY` makes stored SMTP ciphertext unrecoverable (documented in code). This is acceptable for shared hosting but is not a vault.

---

## F. Database security

| Check | Result |
|---|---|
| Engine | MySQL (production, per `DEPLOYMENT.md`); SQLite fallback for dev |
| Host | `localhost` only |
| Remote exposure | **Port 3306 closed externally** (TCP connect timed out) |
| DB file in web root | No; `.db` paths return `403`; SQLite fallback would live in app/instance dir (not served) |
| Credentials | From `DATABASE_URL` env; not in repo |
| SQL injection | **None found.** All access via SQLAlchemy ORM/parameterised queries. The only raw SQL is `text('SELECT 1')` in `preflight.py` (static). |
| Backups / dumps | None reachable (`404`) |
| Schema disclosure | `database_schema.sql` is in the **public repo** (F-21) |
| PII at rest | Leads, Humi conversations, masterclass registrations (name/email/phone) — normal business data, protected by admin auth |
| Error disclosure | ORM errors are caught; `preflight.py` explicitly trims driver messages. No SQL echoed in responses. |

No customer records were read or displayed during this audit.

---

## G. Flask and Passenger

| Control | Status |
|---|---|
| `DEBUG=False` in production | **Yes** (default config is production; `validate_production` refuses DEBUG) |
| Debugger reachable | No — 404/500 pages are templates |
| Session cookie `Secure` | **Yes** (live `Secure`) |
| `HttpOnly` | **Yes** |
| `SameSite` | `Lax` |
| Session fixation | Prevented — `session.clear()` before setting `admin_id` |
| CSRF | **Global** (`CSRFProtect`), live-enforced |
| Password hashing | Werkzeug `generate_password_hash` / `check_password_hash` |
| Timing-safe login | Yes — dummy hash compared for unknown usernames |
| Login throttling | Yes — 5/15 min per user+IP, 20/15 min per IP |
| Legacy default admin | Actively disabled if it still accepts `admin123` |
| First admin bootstrap | Env-driven, 12-char minimum, no default |
| SQL injection | None found (ORM) |
| XSS | Jinja autoescape everywhere except one admin-only `|safe` (F-22); Humi output rendered with `textContent` |
| SSRF | None — no user-supplied URL is fetched |
| Path traversal | Uploads use generated names; traversal probes `404` |
| Open redirect | None — all redirects use `url_for` or the fixed `BASE_URL` |
| Insecure deserialization | None — JSON only, no `pickle`/`yaml.load` |
| Command injection | None — no `subprocess`/`os.system` |
| Upload validation | Magic-byte sniff + 5 MB cap + generated filename + extension from detected type |
| Error handling | 404/500 templates; no traceback leakage |
| CORS | No permissive CORS headers set |
| Rate limiting | Present (in-memory) on forms and Humi (F-23) |
| Admin auth | Session guard on all `/admin/*` routes |

Application weaknesses are catalogued as F-05 to F-08, F-14 to F-17, F-22.

---

## H. AI security (Humi)

Architecture (verified in `services/humi/**`):
- **No tool calling, no function execution, no browsing, no file access.** The only outbound call is a single chat-completions POST to an env-configured provider.
- LLM base URL is **scheme-validated to http(s)** (`_validated_base_url`), blocking `file://`/`ftp://` reads.
- Knowledge retrieval is local keyword scoring over static site content — not attacker-controlled and not fetched from URLs.
- Conversation ownership: a `session_id` is only honoured if the signed Flask session holds the matching id (`_owned_conversation`). Cross-user transcript access is prevented.
- Output rendering: `humi-widget.js` uses `textContent` throughout — model output cannot execute as HTML.
- Rate limits: 12 messages/min, 4 briefs/min, 3 leads/min, 3 bookings/min; per-turn token caps (260 / 700).
- Errors return generic messages; provider error detail is logged truncated, never returned.
- Internal notification emails from Humi **are** HTML-escaped (`html.escape`).

**Prompt-injection assessment:** a visitor can attempt jailbreaks, but there is **no privileged action, secret, file, or other user's data** the model can reach. The system prompt contains only public company knowledge. Residual risk is limited to misleading replies or cost, both bounded by rate/token limits. Indirect injection via knowledge is not possible (static content). **No unauthorized tool execution, file read, `.env` read, or cross-user leakage was found.**

One information leak: `/api/humi/health` discloses that AI is configured and the model name (`openai/gpt-oss-120b`) — F-18.

---

## I. File upload / download

- Uploads: images only (PNG/JPEG/GIF/WEBP) verified by magic bytes, 5 MB cap, generated UUID filename, extension taken from the sniffed type. Rejected files return `None` without leaving partial records.
- Storage: `static/uploads/` is **public by design** (product/blog images). Only two image files are present; both verified as real PNG/WEBP.
- **Risk:** any future non-image or private document placed in `static/uploads/` would be world-readable by URL. There is currently **no** private-document store or authorised-download mechanism. If private customer documents are ever introduced, they must go outside the web root with an authenticated send-file route.
- Directory listing in uploads is off (`404`).
- No malware scanning (not available on shared hosting); acceptable given images-only.

---

## J. Dependencies

`pip-audit -r requirements.txt` → **No known vulnerabilities found.**

OSV cross-check of pinned versions:
- Flask 3.1.3, Flask-SQLAlchemy 3.1.1, Flask-WTF 1.2.1, Flask-Login 0.6.3, WTForms 3.1.1, cryptography 51.0.1, PyMySQL 1.1.1, python-dotenv 1.2.2, gunicorn 22.0.0 → **0 advisories each.**
- **Werkzeug is not pinned.** Flask 3.1.3 pulls `Werkzeug>=3.1`; a fresh install resolves to a patched release. OSV flags Werkzeug **3.1.3** with 4 unique CVEs (CVE-2025-66221, CVE-2026-21860, CVE-2026-27199, CVE-2026-102598) — all **Windows-only `safe_join()` device-name issues**, fixed in 3.1.4/3.1.5/3.1.6/3.1.9. The deployment is Linux, so exploitability is effectively nil, but pinning `Werkzeug>=3.1.9` is free hygiene (F-24).
- `gunicorn` is listed but unused (Passenger serves the app) — harmless.

No dependency confusion indicators (all packages public, no custom indexes). No GitHub Actions to audit.

---

## K. HTTPS and server headers

| Check | Result |
|---|---|
| TLS certificate | Valid — `CN=humisense.com`, Sectigo DV R36, valid 2026-11-13 → 2027-05-30 |
| HTTP → HTTPS | `301` to `https://humisense.com/` |
| `www` → apex | `301` to `https://humisense.com/` |
| HSTS | `max-age=31536000; includeSubDomains` (no `preload`) |
| CSP (enforced) | `default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'self'; form-action 'self'; img-src 'self' data: https:; font-src 'self' https://fonts.gstatic.com data:; connect-src 'self' <GA>; frame-src 'self' <GTM>; manifest-src 'self'; upgrade-insecure-requests` |
| CSP (report-only) | `script-src 'self' 'unsafe-inline' 'unsafe-eval' <GTM> <Tailwind CDN> <cdnjs>; style-src 'self' 'unsafe-inline' <fonts> <cdnjs>` |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `SAMEORIGIN` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | `geolocation=(), microphone=(), camera=()` |
| `X-Powered-By` | Absent (good) |
| `Server` banner | `LiteSpeed` / `X-Turbo-Charged-By: LiteSpeed` (no version) |
| Sensitive-response caching | **No `Cache-Control: no-store` on admin pages** (F-14) |

The enforced CSP is meaningful. The gap is `script-src`/`style-src` remaining report-only with `unsafe-inline`/`unsafe-eval` (F-10) — the templates carry inline handlers and `style` attributes, so this is a known, documented trade-off.

---

## L. Logging, monitoring, incident readiness

Present:
- Dedicated rotating `logs/security.log` for `login_success`, `login_failed`, `login_locked`, `logout`, rejected uploads.
- Application log for exceptions.
- In-database `form_logs` audit trail and `humi_usage_log`.

Gaps / risks:
- **Audit-log IP is poisonable** via `X-Forwarded-For` (F-06).
- **Log injection** possible via newline in `username` (F-16).
- **Recipient emails written to `form_logs`** (F-17).
- No alerting on repeated failures (the data exists; nothing watches it).
- In-memory counters reset on restart, so a restart clears throttle state (F-23).
- No centralised monitoring; shared hosting limits options.

Low-cost/free recommendations (no external data upload without approval): a daily cPanel cron that greps `security.log` for `login_locked`/`login_failed` bursts and emails a digest; cPanel's built-in disk/bandwidth alerts; periodic manual review of `form_logs`. Do **not** ship logs to third parties without approval.

---

## M. Prioritised findings and remediation plan

Severity legend: **CRITICAL** (currently exposed, severe) · **HIGH** (currently exposed or latent with severe impact) · **MEDIUM** · **LOW** · **INFO**.
"Confirmed" = directly observed; "Latent" = not currently exploited but reachable; "Theoretical" = depends on preconditions.

---

### F-01 — GitHub repository is public (source + internal-document disclosure) — **CRITICAL — Confirmed**

1. **Issue:** `humi-design/humisense_website_DEC_2026` is public and contains the full Flask source, admin route map, `AGENTS.md` (security design + known gaps), `DEPLOYMENT.md`, `database_schema.sql`, `deploy.sh`, and audit reports.
2. **Affected:** GitHub repository settings; repository contents.
3. **Evidence:** API `private:false`, `visibility:"public"`, 189 files, 4 commits. No `.env`/credential/PII found.
4. **Impact:** Source-code disclosure; attackers get exact endpoints, admin paths, upload handling, and a written list of existing gaps. Aids targeted attacks and social engineering.
5. **Exploitability:** Trivial — anonymous clone.
6. **Fix:** Set the repository to **Private**. If a public mirror is desired, publish a curated subset only.
7. **Existing files change?** No.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes — GitHub settings change.

---

### F-02 — Jinja templates (including admin templates) publicly downloadable — **HIGH — Confirmed**

1. **Issue:** Every `.html` file under the app root is served as a static file. All templates, including `templates/admin/*.html`, return `200`.
2. **Affected:** `public_html/humisense/templates/**`; server rules.
3. **Evidence:** `/humisense/templates/base.html` 200/8,465; `/humisense/templates/admin/settings.html` 200/10,517; `/humisense/templates/admin/leads.html` 200/18,033; `/humisense/templates/admin/humi_conversation.html` 200/6,284.
4. **Impact:** Source disclosure and admin-surface mapping. No secrets/PII inside templates, but it violates the "no source disclosure" objective and combines badly with the public repo (which enumerates exact paths).
5. **Exploitability:** Trivial with a browser; filenames are guessable and listed in the public repo.
6. **Fix (preferred):** Move the application root above `public_html` and point Passenger's startup file at it. **Interim:** add a deny rule for `templates/` (and `.html/.json/.txt` under the app dir) in `.htaccess`.
7. **Existing files change?** `.htaccess` only (currently absent; `htaccess.example` is a template).
8. **cPanel change?** Yes — Passenger application root / startup file (Setup Python App).
9. **Host support?** Possibly, if the document root cannot be moved.
10. **Approval required?** Yes.

---

### F-03 — Application root inside `public_html` with extension-denylist protection — **HIGH — Confirmed**

1. **Issue:** The app lives at `public_html/humisense/`. Protection relies on a denylist that blocks `.py/.pyc/.sh/.sql/.db/.log/.env/.git` but not `.html/.json/.txt`.
2. **Affected:** Deployment layout; `.htaccess`.
3. **Evidence:** `/humisense/app.py` → 403 (exists, blocked) vs `/app.py` → 404; `requirements.txt` 200, `data/*.json` 200, `maintenance_old.html` 200, `tmp/restart.txt` 200.
4. **Impact:** Any current or future non-denied file (`.html`, `.json`, `.txt`, `.csv`, `.yml`, `.example`) is world-readable. A stray `backup.json`, `notes.html` or export would leak.
5. **Exploitability:** Trivial for known filenames; enumeration is limited because listing is off.
6. **Fix:** Move app root outside the web root; or invert to an allowlist (serve only `static/` and let Passenger handle the rest); or deny all non-`static` paths under `/humisense/`.
7. **Existing files change?** `.htaccess` and/or Passenger config.
8. **cPanel change?** Yes.
9. **Host support?** Possibly.
10. **Approval required?** Yes.

---

### F-04 — No `.gitignore`; secrets/DB/logs not excluded from future commits — **HIGH — Latent**

1. **Issue:** The repository has no `.gitignore`. `.env`, `instance/*.db`, `logs/`, `tmp/`, backups and `__pycache__` are not excluded.
2. **Affected:** Repository root.
3. **Evidence:** `git ls-files` shows no `.gitignore`; it is absent on disk and returns `404` live.
4. **Impact:** One `git add .` from a configured workstation publishes `.env` (LLM key, SMTP password, `SECRET_KEY`, `DATABASE_URL`) and possibly a database with customer PII.
5. **Exploitability:** Accidental, but consequence is total compromise.
6. **Fix:** Add a `.gitignore` covering `.env*`, `instance/`, `logs/`, `*.db`, `*.sqlite*`, `*.log`, `__pycache__/`, `*.pyc`, backups, `tmp/`, `.venv/`.
7. **Existing files change?** Adds `.gitignore`.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes (new file).

---

### F-05 — Unescaped user input in notification/confirmation emails (HTML injection) — **MEDIUM — Confirmed**

1. **Issue:** `FormService.send_admin_notification` interpolates `lead.name/email/phone/company/message`, `form_data` values and `user_agent` into HTML without escaping. `create_lead` sanitises only the five standard fields, not `additional_data`. The masterclass admin notification has the same pattern. (Humi's own emails escape correctly.)
2. **Affected:** `services/form_service.py` (`send_admin_notification`, `send_auto_reply`), `app.py` masterclass admin notification.
3. **Evidence:** f-string HTML with raw `{lead.*}`; `additional_data = {k: v ...}` stored raw and iterated into the email.
4. **Impact:** Attacker-controlled HTML/markup inside admin notification emails — spoofed links, tracking pixels, phishing content in a trusted inbox. Not web XSS (admin templates autoescape).
5. **Exploitability:** Anyone can POST a contact/demo/research/masterclass form.
6. **Fix:** `html.escape()` every interpolated value (as `services/humi/leads.py` already does), or build emails with Jinja autoescape.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-06 — Inconsistent client-IP trust allows audit-log poisoning — **MEDIUM — Confirmed**

1. **Issue:** `app.py:_client_ip()` returns the first `X-Forwarded-For` value unconditionally and is used for all `security_log` entries. The correct helper (`services/client_ip.py`) ignores the header unless `TRUST_PROXY_HEADERS` is set. The login throttle uses `request.remote_addr` (safe), so throttling is unaffected — only the audit trail is.
2. **Affected:** `app.py` (`_client_ip`), security log calls.
3. **Evidence:** `_client_ip()` reads `X-Forwarded-For` with no trust check; `services/client_ip.py` documents the opposite rule.
4. **Impact:** An attacker can hide their real address in login/audit records and plant false IPs, undermining incident response.
5. **Exploitability:** Trivial (set a header).
6. **Fix:** Replace `_client_ip()` with `services.client_ip.client_ip()` and remove the duplicate.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-07 — Weak admin password policy and no MFA — **MEDIUM — Confirmed**

1. **Issue:** `/admin/settings` change-password enforces only 6 characters; `/admin/create-user` enforces no length or format; only the bootstrap admin requires 12. No MFA anywhere.
2. **Affected:** `app.py` (`admin_settings`, `admin_create_user`).
3. **Evidence:** `elif len(new_password) < 6`; `admin_create_user` sets password with no validation.
4. **Impact:** Weak admin credentials; single factor protects the CMS, leads and conversations.
5. **Exploitability:** Depends on password choice; throttling slows but does not prevent guessing.
6. **Fix:** Enforce ≥12 chars (ideally a passphrase check) on every password-set path; add TOTP MFA for admin (requires code + a dependency, e.g. `pyotp`).
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-08 — Long-lived admin session, no idle timeout, no `is_active` recheck — **MEDIUM — Confirmed**

1. **Issue:** `PERMANENT_SESSION_LIFETIME = 7 days`, `session.permanent = True`, `admin_required` checks only `'admin_id' in session`, and logout is a `GET`.
2. **Affected:** `config.py`, `app.py` (`admin_required`, `admin_logout`).
3. **Evidence:** Code as above.
4. **Impact:** A stolen/shared device keeps admin access for up to 7 days; a deactivated admin's existing session keeps working.
5. **Exploitability:** Requires session theft or an unattended device.
6. **Fix:** Shorter lifetime (e.g. 8–12 h) plus idle timeout; re-check `Admin.is_active` in `admin_required`; make logout POST with CSRF.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-09 — Unauthenticated masterclass registration with no rate limit — **MEDIUM — Confirmed**

1. **Issue:** `POST /masterclass/<slug>/register` has no rate limiting and triggers a confirmation email to the submitted address plus an admin notification.
2. **Affected:** `app.py` (`masterclass_register`), `services/email_service.py`.
3. **Evidence:** No throttle call; `EmailService.send_masterclass_confirmation` and admin email invoked; CSRF token is obtainable from the page.
4. **Impact:** Email bombing of arbitrary addresses, mailbox/SMTP quota exhaustion, DB growth, reputational/domain-reputation damage.
5. **Exploitability:** Scriptable with rotating emails and a fetched CSRF token.
6. **Fix:** Add per-IP and per-email rate limits; cap emails per window; consider double opt-in.
7. **Existing files change?** Yes.
8. **cPanel change?** No (optionally mail limits).
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-10 — CSP `script-src`/`style-src` still report-only with `unsafe-inline`/`unsafe-eval` — **MEDIUM — Confirmed**

1. **Issue:** The enforced CSP omits script/style directives; the report-only policy permits inline and eval.
2. **Affected:** `app.py` (`add_seo_headers`), templates with inline handlers/styles.
3. **Evidence:** Live headers; 43 inline `on*` handlers counted in templates.
4. **Impact:** Weaker XSS mitigation; injected inline script would run if an XSS existed.
5. **Exploitability:** Only in combination with an injection flaw (none found), so defence-in-depth.
6. **Fix:** Move inline scripts/handlers/styles to external files and nonces, then merge the report-only policy into the enforced one.
7. **Existing files change?** Yes (many templates).
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-11 — FTP (port 21) exposed — **MEDIUM — Confirmed**

1. **Issue:** TCP 21 is open (Pure-FTPd, TLS-capable, anonymous login disabled).
2. **Affected:** cPanel FTP service.
3. **Evidence:** Banner `220 ... Pure-FTPd [privsep] [TLS] ... No anonymous login`. No login attempted.
4. **Impact:** FTP credentials can traverse in clear if plain FTP is used; an additional credential-guessing surface.
5. **Exploitability:** Low without credentials; credential theft is the risk.
6. **Fix:** Use SFTP/SSH or cPanel File Manager; disable plain FTP in cPanel if not needed; enforce FTPS if FTP must remain.
7. **Existing files change?** No.
8. **cPanel change?** Yes.
9. **Host support?** Possibly.
10. **Approval required?** Yes.

---

### F-12 — SMTP uses TLS only on port 587 — **MEDIUM — Confirmed (code), Latent (config-dependent)**

1. **Issue:** `EmailService.send_email` uses `smtplib.SMTP` and calls `starttls()` only when port == 587; ports 25/465 would send without TLS (465 needs `SMTP_SSL`).
2. **Affected:** `services/email_service.py`, `services/form_service.py`.
3. **Evidence:** `if smtp_port == 587: server.starttls()`.
4. **Impact:** SMTP credentials/mail could traverse in plaintext if an admin configures port 25 or 465.
5. **Exploitability:** Passive network attacker on the host's path.
6. **Fix:** Use `SMTP_SSL` for 465 and `starttls()` for 25/587; refuse unauthenticated plaintext.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-13 — Content/config artefacts served (`data/*.json`, `requirements.txt`, stale pages) — **MEDIUM — Confirmed**

1. **Issue:** Marketing JSON, dependency list, `maintenance_old.html`, `tmp/restart.txt`, `LICENSE` are publicly served from the app dir.
2. **Affected:** `data/`, `requirements.txt`, `maintenance*.html`, `tmp/`.
3. **Evidence:** Table in Section D. `data/*.json` contains **no PII**.
4. **Impact:** Content/stack disclosure; reveals exact dependency versions; stale pages could confuse users/search.
5. **Exploitability:** Trivial.
6. **Fix:** Covered by F-02/F-03 (deny or relocate). Delete stale `maintenance_old.html` from the deployment.
7. **Existing files change?** `.htaccess`; optional file removal (approval).
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-14 — Admin responses lack `Cache-Control: no-store`; `X-Robots-Tag: index, follow` — **LOW — Confirmed**

1. **Issue:** Authenticated admin pages are not marked non-cacheable, and `after_request` sets `X-Robots-Tag: index, follow` for all non-static endpoints including `/admin/*`.
2. **Affected:** `app.py` (`add_seo_headers`).
3. **Evidence:** Live `/admin/login` has no `Cache-Control`; `x-robots-tag: index, follow`.
4. **Impact:** Sensitive pages may be cached by browsers/proxies; crawlers are invited (robots.txt disallows, but the header contradicts).
5. **Exploitability:** Low (requires shared-device/proxy access).
6. **Fix:** Send `Cache-Control: no-store` for `/admin/*` and `/api/*`; set `X-Robots-Tag: noindex, nofollow` there.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-15 — CSV formula injection in leads export — **LOW — Confirmed**

1. **Issue:** `/admin/leads/export` writes user-controlled fields to CSV without neutralising leading `= + - @`.
2. **Affected:** `app.py` (`admin_leads_export`).
3. **Evidence:** `csv.writer` on raw `lead.name/message/...`.
4. **Impact:** Formula execution when an admin opens the CSV in Excel/Sheets.
5. **Exploitability:** Requires an admin to export and open the file.
6. **Fix:** Prefix risky cells with `'` or wrap as text.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-16 — Security-log injection via `username` — **LOW — Confirmed**

1. **Issue:** `username` (form input, only `.strip()`-ed) is written into `security.log` with `%s`; newlines forge log lines.
2. **Affected:** `app.py` (login handlers).
3. **Evidence:** `security_log.warning('login_failed username=%s ip=%s', username, ...)`.
4. **Impact:** Tampered audit trail.
5. **Exploitability:** Trivial.
6. **Fix:** Strip `\r\n`/control chars and cap length before logging.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-17 — Recipient emails written to `form_logs` — **LOW — Confirmed**

1. **Issue:** `send_email` logs `To: {to_email}` into the `form_logs` table.
2. **Affected:** `services/form_service.py`.
3. **Evidence:** `cls.log_action('system', 'email_sent', f"To: {to_email}")`.
4. **Impact:** PII in application logs/DB; broader exposure on any DB dump.
5. **Exploitability:** Indirect.
6. **Fix:** Log only the lead id or a masked address.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-18 — `/api/humi/health` discloses model/config — **LOW — Confirmed**

1. **Issue:** Returns `{"ai_configured":true,"model":"openai/gpt-oss-120b"}`.
2. **Affected:** `services/humi/routes.py`.
3. **Evidence:** Live response.
4. **Impact:** Reveals provider/model to aid targeted prompt attacks.
5. **Exploitability:** Trivial.
6. **Fix:** Return only `{"success": true}` publicly; keep detail internal.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-19 — `__pycache__/*.pyc` committed — **LOW — Confirmed**

1. **Issue:** 9 compiled bytecode files are tracked (and in the public repo); `.pyc` is decompilable.
2. **Affected:** Repository.
3. **Evidence:** `git ls-files | grep __pycache__`.
4. **Impact:** Extra source-disclosure surface; repo noise.
5. **Exploitability:** Trivial.
6. **Fix:** Remove from tracking and ignore (covered by F-04). Note: removing files from tracking is a repo change requiring approval.
7. **Existing files change?** Yes (git rm --cached).
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-20 — `DEPLOYMENT.md` reveals cPanel account/DB name and paths — **LOW — Confirmed (amplified by F-01)**

1. **Issue:** The deployment guide contains the real cPanel account/database name (`humijxhw_****`) and application paths.
2. **Affected:** `DEPLOYMENT.md`.
3. **Evidence:** Lines 49–50, 66, 74 (password is a placeholder).
4. **Impact:** Aids targeted cPanel/DB attacks; no credential disclosed.
5. **Exploitability:** Reconnaissance only.
6. **Fix:** Redact account/db identifiers in the doc; keep it out of any public repo.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-21 — Schema and deploy artefacts in the public repo — **LOW — Confirmed**

1. **Issue:** `database_schema.sql`, `deploy.sh`, `AGENTS.md`, `*_AUDIT.md` are public.
2. **Affected:** Repository.
3. **Evidence:** Repo contents listing.
4. **Impact:** Schema/design disclosure.
5. **Exploitability:** Trivial.
6. **Fix:** Make repo private (F-01); if a public repo is required, keep only deployable code.
7. **Existing files change?** Possibly.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-22 — `|safe` on admin-controlled masterclass content — **LOW — Confirmed**

1. **Issue:** `{{ masterclass.about_content|safe }}` renders stored HTML unescaped.
2. **Affected:** `templates/masterclass_detail.html:121`.
3. **Evidence:** The only `|safe` in the codebase.
4. **Impact:** Stored XSS if an admin account is compromised or a malicious admin exists.
5. **Exploitability:** Requires admin access.
6. **Fix:** Sanitise with an allowlist (e.g. Bleach) or render as escaped text.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### F-23 — In-memory rate limiting — **LOW — Confirmed**

1. **Issue:** Login/Humi/form counters live in process memory; they reset on restart and assume a single process.
2. **Affected:** `services/login_throttle.py`, `services/humi/routes.py`, `services/form_service.py`.
3. **Evidence:** `current_app.extensions[...]` dicts.
4. **Impact:** Limits can be reset by a restart or bypassed if Passenger scales to multiple workers.
5. **Exploitability:** Requires causing restarts or multi-process deployment.
6. **Fix:** Keep as-is for a single process; document the assumption; if scaling, move to a shared store.
7. **Existing files change?** No (documentation).
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** No.

---

### F-24 — Werkzeug unpinned (Windows-only CVEs at 3.1.3) — **LOW — Confirmed (advisory), Not exploitable on Linux**

1. **Issue:** `requirements.txt` does not pin Werkzeug; 3.1.3 carries 4 unique CVEs (all Windows `safe_join()` device-name issues).
2. **Affected:** `requirements.txt`.
3. **Evidence:** OSV; fixed in 3.1.4/3.1.5/3.1.6/3.1.9.
4. **Impact:** Negligible on Linux; matters if the app is ever run on Windows.
5. **Exploitability:** Not on this deployment.
6. **Fix:** Add `Werkzeug>=3.1.9` to requirements.
7. **Existing files change?** Yes.
8. **cPanel change?** No.
9. **Host support?** No.
10. **Approval required?** Yes.

---

### Informational

- **F-25** `/wp-admin/` returns a `200` anti-bot interstitial (host WAF), not WordPress. No action.
- **F-26** A stray `robots.txt` (containing `<meta name="robots" content="noindex">`) is served at `/humisense/robots.txt`. The real `/robots.txt` route is correct. Remove the stray file when convenient.
- **F-27** `services/humi/admin.py:_same_origin` docstring says "The site has no CSRF token system"; CSRF is in fact global. Documentation drift only.
- **F-28** `User` model and `login_manager.user_loader` are vestigial (admin auth uses `session['admin_id']`). Dead code.
- **F-29** No `/.well-known/security.txt`; no HSTS `preload`; session cookie has no `__Host-` prefix. Optional hardening.
- **F-30** `gunicorn` is required but unused (Passenger serves the app). Harmless.

---

## Positive controls verified (do not regress)

- Global CSRF enforced (live `400 "The CSRF token is missing."`).
- Session cookie `Secure; HttpOnly; SameSite=Lax`; `session.clear()` on login.
- HSTS; enforced CSP subset; `nosniff`; `SAMEORIGIN`; `Referrer-Policy`; `Permissions-Policy`.
- HTTP→HTTPS and `www`→apex `301`; valid TLS.
- No debug traceback on 404/500.
- `SECRET_KEY` no default + 32-char production guard; production refuses `DEBUG`.
- Legacy `admin/admin123` disabled; first admin env-driven with 12-char minimum.
- Timing-safe login; password hashing; login throttling (5/15 min, 20/IP).
- ORM-only DB access (no SQL injection found).
- Upload magic-byte validation + 5 MB cap + generated filename.
- Humi: no tools, no file/network access, scheme-validated LLM URL, session-bound conversations, `textContent` rendering, rate/token limits, escaped notification emails.
- Secrets encrypted at rest (Fernet from `SECRET_KEY`); SMTP password masked in UI.
- No `.env`/credential/PII in any of the 4 commits.
- MySQL 3306 and SSH 22 closed externally; directory listing disabled.
- Sensitive extensions blocked (`.py/.pyc/.sh/.sql/.db/.log/.env/.git`).

---

## Prioritised remediation plan

**Phase 1 — immediate, highest impact (approval needed)**
1. Make the GitHub repository **private** (F-01).
2. Add `.gitignore` and untrack `__pycache__` (F-04, F-19).
3. Add `.htaccess` deny rules for `templates/` and non-public extensions under `/humisense/` — or, preferably, move the app root above `public_html` (F-02, F-03, F-13).
4. Remove `maintenance_old.html` and the stray `robots.txt` from the deployment (F-13, F-26).

**Phase 2 — application fixes (approval needed, code changes)**
5. Escape all email-interpolated values (F-05).
6. Replace `_client_ip()` with `services.client_ip.client_ip()` (F-06).
7. Sanitise the `username` before logging (F-16).
8. Enforce ≥12-char passwords on every admin password path (F-07).
9. Shorten admin session lifetime, add idle timeout, re-check `is_active`, POST logout (F-08).
10. Rate-limit masterclass registration and cap notification emails (F-09).
11. Add `Cache-Control: no-store` and `noindex` for `/admin/*` and `/api/*` (F-14).
12. Neutralise CSV formula injection (F-15); mask emails in logs (F-17); trim `/api/humi/health` (F-18).
13. Fix SMTP TLS handling for 25/465/587 (F-12).
14. Pin `Werkzeug>=3.1.9` (F-24).

**Phase 3 — hardening (approval needed)**
15. Add TOTP MFA for admin (F-07).
16. Migrate inline scripts/handlers/styles to external files, then enforce script/style CSP (F-10).
17. Sanitise `about_content` or escape it (F-22).
18. Redact identifiers in `DEPLOYMENT.md` (F-20).

**Phase 4 — cPanel / host (approval needed; some need Namecheap)**
19. Disable plain FTP / use SFTP (F-11).
20. Confirm filesystem permissions (private dirs 700, secret files 600, app files minimum read) — verification only in Phase 1; changes require approval.
21. Confirm MySQL user grants are least-privilege and remote access is off.
22. Enable GitHub secret scanning and branch protection on `main`.

**Phase 5 — monitoring (no external upload without approval)**
23. Daily cron digest of `security.log` for lockouts/failure bursts; periodic `form_logs` review.

---

## 20. Final file-integrity verification

| Check | Result |
|---|---|
| Git status | Empty (clean) before and after |
| HEAD | `b94f103a99ce193b4fead2ea05547642d761cd9d` — unchanged |
| Tracked-file SHA-256 | All **189** files identical before/after |
| Files modified | **None** |
| Files deleted/renamed | **None** |
| Database records/schema changed | **None** (no write requests were sent; only rejected POSTs that wrote nothing) |
| Credentials changed | **None** |
| Production configuration changed | **None** |
| GitHub commits/pushes | **None** |
| Deployments | **None** |
| Report location | `/workspace/security_audit/HUMISENSE_SECURITY_AUDIT_2026-12-14.md` (outside the application directory) |

Baseline artefacts: `/tmp/audit_baseline/head.txt`, `/tmp/audit_baseline/tracked_sha256.txt`, `/tmp/audit_baseline/git_status.txt`.

---

## Confirmed vs unverified — summary

- **Confirmed by direct observation:** F-01, F-02, F-03, F-04, F-06, F-10, F-13, F-14, F-18, F-20, F-21, F-23, F-24, F-25, F-26, and all positive controls marked live.
- **Confirmed by code review:** F-05, F-07, F-08, F-09, F-12, F-15, F-16, F-17, F-19, F-22, F-27, F-28, F-30.
- **Inferred / requires host access:** exact document root, `.htaccess` contents, file permissions, Passenger config, MySQL grants, installed Werkzeug version, cPanel FTP settings.

---

*End of report. No changes were made to the website, its files, its database, its credentials, its hosting configuration, or its GitHub repository. Awaiting explicit approval before any remediation.*
