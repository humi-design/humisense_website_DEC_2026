# AGENTS.md

Repository context for agents working on the Humisense website.

## Stack

- Flask application factory-less single `app.py` (~800 lines), SQLAlchemy models in `models.py`,
  WTForms in `forms.py`, extensions in `extensions.py`, business logic in `services/`.
- Templates: Jinja2, extending `templates/base.html`. Design system lives in
  `static/css/humi.css` (CSS custom properties: `--ink*`, `--bg*`, `--line*` for colour,
  `--r-*` for radii, `--sp-*` for spacing). `base.html` links `humi.css`, `legacy.css`
  and `hero-system.css`; `seo-pages.css` is linked per page by the SEO templates.
  Tailwind is loaded via CDN config in `base.html` for utility classes only.
- Content is data, not templates: `content/*.py` holds services, industries, articles,
  FAQs, legal and hub copy. Routes render those dicts through shared templates.

## Running locally

```bash
python3 -m pip install -r requirements.txt   # Flask 3.0.0 et al.
python3 app.py                 # http://127.0.0.1:5000
```

Dependencies: Flask, Flask-SQLAlchemy, Flask-Migrate, alembic. SQLite database at
`instance/humisense.db`. Mail credentials come from the environment
(`MAIL_USERNAME`, `MAIL_PASSWORD`) — there are no defaults.

The sandbox image is rebuilt between sessions and does not keep installed packages, so
run the `pip install` line first if `ModuleNotFoundError: flask` appears. Product and
course data live in JSON modules that the reloader does not watch — restart the server
after editing them.

## SEO architecture

- `seo.py` is the single source of metadata: `SITE`, `PAGE_SEO`, `meta()`, `page()`,
  `canonical()`, `graph()`, and the schema builders (`organization_schema()`,
  `website_schema()`, `service_schema()`, `article_schema()`, `faq_schema()`,
  `breadcrumb_schema()`). Every page passes a `seo` dict to `render_template`.
- `templates/base.html` renders title, description, canonical, robots, Open Graph,
  Twitter card and the JSON-LD graph from that dict. Never hardcode titles in child
  templates.
- Service routes are registered one per slug in `_register_service_routes()` so each
  slug gets its own `url_for` endpoint (e.g. `ai_automation`, `rfq_automation`).
- `/sitemap.xml` and `/robots.txt` are generated in `app.py` from the same content
  modules, so new content is picked up automatically.

## Adding a page

1. Add the content dict to the relevant `content/*.py` module.
2. Add the metadata entry to `PAGE_SEO` in `seo.py` (unique title and description;
   description 120–160 characters).
3. Add the route in `app.py`, passing `seo=seo_lib.page('<key>', jsonld=...)`.
4. Link it from a hub page or the footer so it is crawlable and appears in the sitemap.
5. Run the validation script pattern: fetch every route, assert HTTP 200, unique
   `<title>`, one `<h1>`, valid JSON-LD, canonical matches the path.

## Content rules

- Do not fabricate clients, testimonials, certifications, awards, ratings or outcome
  percentages. Case studies are framed as "reference implementations" describing system
  design.
- Do not claim SOC 2, ISO 27001, uptime SLAs or client counts that cannot be evidenced.
- Every commercial page needs: H1, problem, approach, what is delivered, limits, FAQs,
  internal links, CTA.
- FAQ answers lead with a direct answer in the first sentence (AEO/GEO), then detail.

## Conventions

- British spelling in prose ("optimisation", "organisation"), except in code identifiers.
- Templates keep existing class names; new SEO page styles go in `static/css/seo-pages.css`
  and must reuse the `--ink*` / `--bg*` / `--line*` / `--r-*` / `--sp-*` tokens from `humi.css`.
  Small chips and labels use `--r-sm`; `--r-pill` is reserved for navigation links.
- Analytics: `static/js/analytics.js` pushes to `dataLayer` for GTM container
  `GTM-WJKSCNR3`. Events: `cta_click`, `contact_email_click`, `contact_phone_click`,
  `generate_lead`, `scroll_depth`. No personal data in events.
- Consent: `base.html` sets Google Consent Mode v2 defaults (analytics denied) before
  the GTM snippet. `initConsent()` in `static/js/humi.js` shows `#consent-banner`,
  stores the choice in `localStorage['humi-consent']` and calls
  `gtag('consent','update',…)`. The cookie policy copy in `content/pages.py` describes
  this behaviour — update both together.
- Product pages: `templates/product_detail.html` renders the API tab and the "View API
  Docs" button only when `product.api_example` is set; five of six products have none.

## Phase 2 audit findings (2026-11-20)

- Third-party assets are now vendored in `static/vendor/` — the site previously
  loaded `lenis@1.0.42` from unpkg, **a version that does not exist** (39-byte error
  page returned), so smooth scrolling was silently dead. Never point a `<script src>`
  at an unpinned CDN URL; vendor it and confirm `window.<Global>` is defined.
- `sweetalert2` is only used by `course_detail.html`, so it loads in that template's
  `extra_scripts` block rather than site-wide in `base.html`.
- GSAP and ScrollTrigger were unused by any live page and have been removed.
- Heading hierarchy: card headings are `h3`; section headings must be `h2`. Tab panels
  in `product_detail.html` have a visually-hidden `h2` so their `h3` children are legal.
- Honest disclaimers (`.seo-case-study-note`), consent copy (`.consent__text`) and
  deliverable lists (`.seo-tags li`) are body text, not micro-labels — keep them at
  `--t-sm` / ≥0.78rem. `--t-xs` bottoms out at ~11.5px and is for eyebrows only.
- Audit scripts live in `/tmp/aud` (Playwright): `regress.js` (routes/meta), `sem.js`
  (headings), `crawl.js` (internal links), `contrast.js` (both themes), `qa.js`
  (responsive/tiny text/alt), `formtest.js`, `cookietest.js`, `perf.js`, `schema.js`.

## Phase 3: content integrity + accessibility verification (2026-11-24)

Verified state — all 60 sitemap URLs return 200 with unique title/description/canonical,
no accidental noindex, no broken internal links, no horizontal mobile overflow at 390px.

Content-integrity fixes this pass:
- Generic AI-template copy removed from `data/services.json` (12 descriptions),
  `data/courses.json` (11 descriptions), `templates/services.html` CTA,
  `templates/about.html` CTA (also killed a dead `href="#"` "View Careers" button).
- Unverified response-time promises removed: "within 24 hours" in `app.py` (flash +
  JSON reply), `templates/contact.html`, `templates/course_detail.html`; "same day,
  even during busy periods" outcome in `content/industries.py`.
- `data/products.json` already carries honest `stage` (`live`/`development`/
  `prototype`) and `pricing` copy — `templates/products.html` renders stage badges.
  Prototype/development products explicitly say "not available for purchase".
  Do not add a `stage` default that implies availability.

Contrast: root cause was `.env` blocks remapping `--ink` to cream while
`.btn-secondary`/`.btn-outline` kept a glass-white background. Fixed with env-scoped
legacy aliases in `static/css/environments.css`. `.hero-grid__tile--solid` in
`hero-system.css` now uses Rich Purple→Deep Blue so white ink clears 7:1. Remaining
"failures" in the audit are false positives: gradient `background-clip:text` wordmarks
and low-opacity watermarks — both computed against `rgba(0,0,0,0)`.

Performance (measured locally, Playwright + PerformanceObserver):
- CLS 0.064 homepage / 0 content pages. LCP 148–172ms homepage, 1.2–1.5s content.
- `three.min.js` (594KB) loads only on ≥721px with ≥4 deviceMemory/hardwareConcurrency,
  gated on WebGL support. Mobile homepage transfers 199KB / 13 requests — never fetches it.
  Keep that gate; removing it would hand phones a 600KB bill for a hero.

Accessibility: 14 tab stops all show a visible focus ring; `prefers-reduced-motion`
forces every hero element to `opacity:1; transform:none` (verified no text left hidden).
Single GTM container `GTM-WJKSCNR3` (head script + body noscript), consent defaults
set before it.

Fabrication guard: `Organization` schema carries only real details (Mumbai address,
`info@humisense.com`, `+91-8424849942`). No `aggregateRating`, `review`, `award`,
`numberOfEmployees` or `sameAs` — keep it that way. Case studies are labelled
"Reference implementation"; blog `Article` author is `#organization`, not a fake person.
`/research` "Working notes" is driven by `data/research.json`; `data/team.json` is `[]`
so the team section correctly renders nothing.


## Home hero (Restaurant Growth Agent)

The homepage hero is a working simulation of a system Humisense would ship, not a
3D sculpture. The WebGL hero (`hero-3d.js`, `vendor/three.min.js`, the
`{% block hero_scripts %}` loader) was removed in commit `a24370d`; the two JS
files remain on disk unreferenced and can be deleted. Three.js is now requested
on zero pages.

Files, all homepage-only:

- `templates/components/restaurant_growth_agent.html` — 8 nodes, 8 panels, 7 wires
- `static/css/restaurant-growth-agent.css` — every selector scoped under `.rga`
- `static/js/restaurant-growth-agent.js` — the sequencer
- `templates/components/home_hero.html` — headline/CTAs and the app, as
  siblings; `.hero.css` decides whether they sit beside each other or stack
- `static/css/hero.css` — cream theme; the `.product-plate` block is shared with
  the product pages and must stay

Wiring lives in `templates/home.html`: stylesheet in `extra_head`, script in
`extra_scripts`. Do not add the component to `base.html` — it is deliberately
loaded on one page.

Invariants worth keeping:

- `stage` is the single source of truth; Play/Step/Replay move that index and the
  DOM is a projection of it. Do not add a parallel "current node" variable.
- Two stages are gated on a human decision (combo approval, campaign approval).
  Autoplay parks there and the log stops until a decision is made. That is what
  makes "manager approval" a real step rather than a label.
- Clicking a node while the run is live pauses it and pins the panel
  (`pinned = true`). Without the pin the next auto-advance replaces the panel
  mid-read and the approve/reject buttons are unreachable. `showPanel(node, true)`
  forces a switch; the sequencer calls it unforced so the pin holds.
- Connectors are drawn from measured node positions, so the diagram survives any
  width instead of shearing against fixed coordinates.
- The sequencer is timer-driven, not an animation loop. Keep it that way: the
  site already runs a continuous rAF loop, and a second one doubles idle work.
- Everything is labelled simulation — console header, WhatsApp panel, analytics
  panel. Do not add figures that read as customer results.

Panel titles are `h2` (they are siblings of the `h1`); making them `h3` creates a
heading-level jump.

Layout: the two children of `.hero__inner` are a single column below 1181px and a
two-column grid above it (copy left, app right). 1181px is not arbitrary — it is
the app's own breakpoint, where `.rga__body` folds its graph into one column. Put
that folded app in a half-width slot and it grows past 1000px tall, so side-by-side
only holds while the app can still lay out its two-column body. Keep the two
breakpoints aligned if either moves.

Do not shrink the app with `transform: scale()`. Its type is fixed in px, and the
console tags already sit at 8.8px; scaling would push them under ~7px, below the
point where an app UI still reads as an app. Reduce its footprint by the column
ratio instead.

## Security conventions

- **No committed secrets.** `SECRET_KEY` has no default. Development generates an
  ephemeral key; production refuses to boot without a 32+ character key and with
  `DEBUG` on (`validate_production` in `config.py`). Local runs need
  `FLASK_ENV=development`; the default config is production.
- **No default admin.** The first admin is created from `ADMIN_USERNAME` /
  `ADMIN_PASSWORD` (12-character minimum). Startup disables any legacy `admin`
  account that still accepts `admin123`.
- **CSRF is global.** `CSRFProtect` is registered in `extensions.py`, so every
  state-changing route needs a token. Add
  `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` to new
  POST forms, and send the `X-CSRFToken` header (the page exposes a `csrfToken`
  global and a `csrf-token` meta tag) from `fetch` calls.
- **Secrets in the database** go through `services/secret_store.py`, keyed off
  `SECRET_KEY`. Never render a stored secret back into a form; show a mask.
- **Login throttling** lives in `services/login_throttle.py`; call
  `is_locked` / `record_failure` / `record_success` for any new login surface.
- Do not log credentials, tokens or recipient addresses.
- **Security headers** are set in one place: the `after_request` hook in
  `app.py`. It sends `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`, HSTS on HTTPS, and the CSP pair.
  `Content-Security-Policy` is enforced for `default-src`, `object-src`,
  `frame-ancestors`, `form-action` and `base-uri`. `script-src` and `style-src`
  are **report-only** because the templates still carry inline `<script>` blocks,
  inline `on*` handlers and `style` attributes. Before enforcing them, move
  those to external files in `static/js` / `static/css`, then merge the
  report-only policy into the enforced one. Adding a new external script or
  stylesheet host means adding it to both policies.
- **Uploads are validated by content, not name.** `upload_image()` in `app.py`
  sniffs the magic bytes, caps the size at 5MB, and writes a generated filename
  whose extension comes from the detected type. An extension check alone lets a
  script renamed `.jpg` be stored and served from `static/uploads`.
- **Security events** are written to `logs/security.log` through
  `security_log` (`login_success`, `login_failed`, `login_locked`, `logout`).
  Add an event for any new authentication or destructive admin action. Never
  pass a password, token or address into it.
- **Humi conversations are bound to the browser session.** A `session_id` is a
  bearer token, so `_conversation_for()` / `_owned_conversation()` in
  `services/humi/routes.py` resolve it only when the signed Flask session holds
  the matching id. Never load a conversation straight from a client-supplied id.
  Rate limiting keys off the session plus the address, never the client id.
- **`.env` may live outside the web root.** Set `HUMISENSE_ENV_FILE` to an
  absolute path to keep credentials out of a URL-reachable directory; the loader
  then ignores any `.env` in the project root.
- **Nothing that can hold a secret is committed.** `.gitignore` covers logs,
  databases, `instance/`, backups and `.env*`. A `stderr.log` with a live SMTP
  password was once committed; treat any tracked log as a credential leak.
- **`.htaccess` is not in the repo.** `htaccess.example` holds the
  Apache/LiteSpeed rules (deny dotfiles and `*.py`, no directory listing,
  uploads never executable). Copy it to `.htaccess` only after confirming the
  host honours it; Namecheap runs LiteSpeed and a bad directive returns 500.
