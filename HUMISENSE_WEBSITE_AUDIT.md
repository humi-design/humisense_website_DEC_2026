# Humisense Website Audit

State of the application as found at `origin/main` (`4c6c8e7`), before the
NenoTechnology-inspired transformation.

## Architecture

- **Framework:** Flask, single application module `app.py`.
- **Templating:** Jinja2 with `base.html` inheritance.
- **Data:** Python module-level lists (`products_data`, `services_data`,
  `courses_data`, `industries_data`, `blog_data`, `research_data`, `team_data`,
  `testimonials_data`) plus SQLite for form submissions, leads, enrolments,
  newsletter and admin.
- **Auth:** Flask-Login session auth for `/admin/*` only. No public login.
- **Forms:** POST to `/api/contact`, `/api/demo`, `/api/enroll`,
  `/api/newsletter`, `/api/research`. All persist to SQLite and return JSON.
- **Analytics:** GTM `GTM-WJKSCNR3`, Consent Mode v2, `static/js/analytics.js`
  with click/scroll/form events.
- **SEO:** `seo.py` builds per-route title, description, canonical, robots and
  JSON-LD. `sitemap.xml` and `robots.txt` are generated routes.
- **Deployment:** Flask served behind a proxy; static files under `static/`.

## Stylesheet and script inventory

| File | Lines | Loaded on | Role |
| --- | --- | --- | --- |
| `humi.css` | 2213 | all | Design tokens, type, buttons, nav, footer |
| `legacy.css` | 602 | all | Tailwind-like utility fallbacks |
| `hero-system.css` | 1415 | all | `page-hero` variants and their visuals |
| `environments.css` | 747 | all | `env--*` section background treatments |
| `hero.css` | 369 | all | Homepage hero |
| `intelligence.css` | 872 | all | Homepage intelligence layer |
| `xp.css` | 2536 | all | Homepage experience layer |
| `pages.css` | 958 | **non-home only** | Interactive page components |
| `seo-pages.css` | 781 | per-page | Long-form page typography |

The homepage renders **zero** `page-hero` markup. It uses `env--*` section
classes and the `xp-*` / `intelligence-*` layers. This means `hero-system.css`
and `environments.css` are shared, and anything added to them must not alter
existing selectors — so new work goes in a separate, page-scoped stylesheet.

## Protected baseline

| Item | Value |
| --- | --- |
| Homepage response SHA-256 (first 16) | `b7841d948b8aace7` |
| Homepage static assets | 20 files, hashes in `/tmp/base/home-assets.sha256` |
| Homepage template | `templates/home.html` (451 lines) — must not change |
| Homepage scripts | `js/humi.js`, `js/intelligence.js`, `js/hero-system.js`, `js/xp/*` |

## Public routes

| URL | Route fn | Template | Content | Backend |
| --- | --- | --- | --- | --- |
| `/` | `home` | `home.html` | Locked homepage | — |
| `/products` | `products` | `products.html` | 6 products, 3 stages | — |
| `/products/<id>` | `product_detail` | `product_detail.html` | 6 detail pages | — |
| `/services` | `services` | `services.html` | 12 services | — |
| `/ai-automation` … `/business-process-automation` | per-service | `service_page.html` | 10 service pages | — |
| `/industries` | `industries` | `hub_page.html` | 6 industries | — |
| `/industries/<slug>` | `industry_page` | `industry_page.html` | 6 pages | — |
| `/courses` | `courses` | `courses.html` | 11 courses | — |
| `/courses/<id>` | `course_detail` | `course_detail.html` | 11 pages + enrol form | `/api/enroll` |
| `/research` | `research` | `research.html` | Papers + submit form | `/api/research` |
| `/blog` | `blog` | `blog_index.html` | 12 articles | — |
| `/blog/<slug>` | `blog_article` | `blog_article.html` | 12 articles | — |
| `/case-studies` | `case_studies` | `case_studies_page.html` | 4 sectors | — |
| `/about` | `about` | `about.html` | Company, team | — |
| `/contact` | `contact` | `contact.html` | Contact form | `/api/contact` |
| `/faqs` | `faqs` | `faqs_page.html` | 18 Q&A | — |
| `/resources` | `resources` | `hub_page.html` | Resource hub | — |
| `/privacy`, `/terms`, `/cookies` | legal | `legal_page.html` | Policy text | — |
| `/masterclass/<slug>` | `masterclass_detail` | `masterclass_detail.html` | Promo pages | registration |
| `/premium` | `home_premium` | — | Alternate homepage | — |

## Findings

1. **Pages are structurally uniform.** Every non-home page uses the same
   `page_hero` → one or two sections → CTA shape. Content is present and
   substantive (700–1,000 words on service and industry pages), but the
   *presentation* does not vary by page purpose.
2. **Numbered-section spine absent.** No page uses the `01 / 02 / 03` section
   numbering that gives long pages a sense of place.
3. **No "Ideal for" or "Tangible deliverables" sections** on service pages —
   the two sections a buyer reads before enquiring.
4. **Product pages describe rather than show.** No interface preview.
5. **Contact page** puts the form first; the "what happens next" reassurance
   that reduces enquiry friction is missing.
6. **Blog index** has a category filter but no featured article and no read
   time.
7. **Industry pages** lead with capabilities rather than challenges.
8. **SEO is in good order** — unique titles, descriptions, canonicals and
   JSON-LD on all 60 sitemap URLs; must be preserved exactly.

## What must not change

- `templates/home.html` and every asset it loads.
- `templates/components/navbar.html` and `footer.html` behaviour (may be
  visually unchanged; no restructure).
- All Flask routes and their URL strings.
- Form POST endpoints and their JSON contracts.
- Every page's `<title>`, meta description, canonical, robots and JSON-LD.
- `robots.txt` and `sitemap.xml` output.
