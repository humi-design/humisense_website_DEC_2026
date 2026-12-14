import os
import json
import uuid
import re
import logging
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, abort
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy import func

# Load .env before config is imported: Config reads LLM_API_KEY (and friends)
# from the process environment at import time, so a later load would be too
# late. load_dotenv never overwrites variables that are already set, so
# passenger_wsgi.py keeps working unchanged.
#
# HUMISENSE_ENV_FILE lets the file live outside public_html, which is the
# arrangement cPanel hosting wants: a file reachable by URL is one
# misconfigured handler away from being downloaded. When the variable is set
# only that path is read, so a stray .env in the web root cannot shadow it.
from dotenv import load_dotenv
_env_file = os.environ.get('HUMISENSE_ENV_FILE')
if _env_file:
    load_dotenv(_env_file)
else:
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

from config import config, validate_production, report_missing_config
from services.client_ip import client_ip
from extensions import db, init_extensions
from models import (Contact, Newsletter, CourseEnrollment, ResearchSubmission, User, Admin, Lead, SiteSettings, FormLog,
                    Masterclass, MasterclassRegistration, MasterclassAnalytics, MasterclassEmailLog)
from forms import (ContactForm, NewsletterForm, EnrollmentForm, ResearchSubmissionForm, DemoRequestForm,
                   MasterclassForm, MasterclassRegistrationForm, MasterclassSettingsForm)
from services import login_throttle, secret_store
from services.form_service import FormService
from services.email_service import EmailService
import seo as seo_lib
from content.services import SERVICES, SERVICES_BY_SLUG
from content.industries import INDUSTRIES, INDUSTRIES_BY_SLUG
from content.articles import ARTICLES, ARTICLES_BY_SLUG
from content.faqs import FAQ_GROUPS, ALL_FAQS
from content.home import (HOME_SERVICES, home_products, home_courses,
                          home_research)
from content.pages import (LEGAL_PAGES, CASE_STUDIES, service_hub, industry_hub,
                           resources_hub)


# Admin authentication decorator
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_id' not in session:
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function


# A valid hash of a random value, compared against when a username does not
# exist so that a failed login costs the same time either way.
_DUMMY_HASH = generate_password_hash('humisense-dummy-password-for-timing')


def save_json_data(filename, data):
    """Save data to JSON file."""
    with open(os.path.join('data', f'{filename}.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)


def allowed_image(filename):
    """Check if the file extension is allowed for images."""
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# Leading bytes of the formats allowed above. An extension is a claim by the
# browser; these are what the file actually is. Without this check a script
# renamed to .jpg is stored and served from /static/uploads.
_IMAGE_SIGNATURES = (
    (b'\x89PNG\r\n\x1a\n', 'png'),
    (b'\xff\xd8\xff', 'jpg'),
    (b'GIF87a', 'gif'),
    (b'GIF89a', 'gif'),
    (b'RIFF', 'webp'),  # further checked below for the WEBP tag
)

MAX_IMAGE_BYTES = 5 * 1024 * 1024


def _sniff_image(stream):
    """Return the detected image type, or None when the bytes are not one.

    Reads only the header and rewinds, so the caller can still save the file.
    """
    head = stream.read(12)
    stream.seek(0)
    if len(head) < 12:
        return None
    for signature, kind in _IMAGE_SIGNATURES:
        if head.startswith(signature):
            if kind == 'webp' and head[8:12] != b'WEBP':
                continue
            return kind
    return None


def upload_image(file):
    """Upload an image file and return the URL path. Returns None if no file or invalid."""
    if not (file and file.filename and allowed_image(file.filename)):
        return None

    # A rejected file must not leave the visitor with a half-valid record, so
    # every failure below simply returns None and the caller keeps the old value.
    detected = _sniff_image(file.stream)
    if detected is None:
        app.logger.warning(
            'Rejected upload: content does not match an allowed image type '
            '(declared name %r)', secure_filename(file.filename))
        return None

    file.stream.seek(0, os.SEEK_END)
    size = file.stream.tell()
    file.stream.seek(0)
    if size == 0 or size > MAX_IMAGE_BYTES:
        app.logger.warning('Rejected upload: size %s bytes out of range', size)
        return None

    # Store under a generated name with an extension taken from the sniffed
    # type, never from the client-supplied filename.
    unique_filename = f'{uuid.uuid4().hex}.{detected}'
    upload_folder = os.path.join(app.root_path, 'static', 'uploads')
    os.makedirs(upload_folder, exist_ok=True)
    file_path = os.path.join(upload_folder, unique_filename)
    file.save(file_path)
    return f"/static/uploads/{unique_filename}"

# Create Flask application
app = Flask(__name__)
app.config.from_object(config[os.environ.get('FLASK_ENV', 'default')])
validate_production(app)
report_missing_config(app)

# Initialize extensions
db = init_extensions(app)


def _configure_security_log(app):
    """Send security events to their own rotating file.

    Kept separate from the application log so an operator can watch one file
    for logins, lockouts and rejected uploads without reading every traceback.
    Values that identify a person (passwords, tokens, email addresses) are
    never written here; only the username, the address and the outcome.
    """
    from logging.handlers import RotatingFileHandler

    log_dir = os.environ.get('SECURITY_LOG_DIR') or os.path.join(
        app.root_path, 'logs')
    try:
        os.makedirs(log_dir, exist_ok=True)
        handler = RotatingFileHandler(
            os.path.join(log_dir, 'security.log'),
            maxBytes=2 * 1024 * 1024, backupCount=5, encoding='utf-8')
    except OSError:
        # A read-only deploy must still start; fall back to the app logger.
        app.logger.warning('Security log file unavailable; using app logger')
        return app.logger

    handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s %(message)s'))
    logger = logging.getLogger('humisense.security')
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        logger.addHandler(handler)
    return logger


security_log = _configure_security_log(app)


def _client_ip():
    """Best-effort caller address for the audit trail.

    Passenger sets REMOTE_ADDR itself, so the header is only consulted when the
    request actually arrived through a proxy.
    """
    forwarded = request.headers.get('X-Forwarded-For')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.remote_addr or 'unknown'

# Create all database tables if they don't exist
with app.app_context():
    db.create_all()

# Humi — AI Business Concierge. The blueprint is registered here and the LLM
# client is bound to this app's config; neither does any work until a visitor
# sends a message.
from services.humi.routes import bp as humi_bp  # noqa: E402
from services.humi.llm import llm as humi_llm  # noqa: E402

humi_llm.init_app(app)
app.register_blueprint(humi_bp)

from services.humi.admin import register as register_humi_admin  # noqa: E402

register_humi_admin(app, admin_required)

# Load data files
def load_data(filename):
    """Load JSON data from data directory.

    The encoding is explicit: Passenger runs this app under an ASCII locale, so
    the default text encoding is not UTF-8 and a single em dash in the JSON
    aborts startup with UnicodeDecodeError.
    """
    try:
        with open(os.path.join('data', f'{filename}.json'), 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return []

# Data for pages
products_data = load_data('products')
services_data = load_data('services')
courses_data = load_data('courses')
research_data = load_data('research')
# Testimonials are managed in admin but never rendered on the public site: the
# previous records were fabricated and no client has approved a quote.
testimonials_data = load_data('testimonials')

def _disable_legacy_default_admin():
    """Deactivate the old shipped credential.

    Earlier versions created an "admin" account with the password "admin123" on
    first boot. Deployments that ran that version still carry the account, so
    removing the code alone leaves a working published login. Accounts that
    still accept the old password are disabled here; an operator who already
    changed the password keeps their access.
    """
    legacy = Admin.query.filter_by(username='admin').first()
    if not legacy or not legacy.is_active:
        return
    if not legacy.check_password('admin123'):
        return

    replacement = (os.environ.get('ADMIN_USERNAME') or '').strip()
    if replacement and replacement != 'admin':
        legacy.is_active = False
        db.session.commit()
        print(
            'Disabled the legacy "admin" account because it still used the '
            'published default password.'
        )
        return

    print(
        'SECURITY: the "admin" account still uses the published default '
        'password and is ACTIVE. Set ADMIN_USERNAME and ADMIN_PASSWORD, then '
        'restart, to replace it. Until then anyone can log in.'
    )


# Initialize admin user if not exists
def init_admin_user():
    """Bootstrap the first admin from ADMIN_USERNAME / ADMIN_PASSWORD.

    There is deliberately no built-in default password: an account with a
    published credential on a public site is an open door to the CMS, the
    enquiry data and the customer records behind it. If the variables are not
    set we create nothing and say how to set them.
    """
    with app.app_context():
        _disable_legacy_default_admin()

        # Check for an active admin, not any admin: the remediation above may
        # have just deactivated the only account, which must not block setup.
        if Admin.query.filter_by(is_active=True).first():
            return

        username = (os.environ.get('ADMIN_USERNAME') or '').strip()
        password = os.environ.get('ADMIN_PASSWORD') or ''

        if not username or not password:
            print(
                'No admin account exists. Set ADMIN_USERNAME and ADMIN_PASSWORD '
                'in the environment, then restart, to create the first admin.'
            )
            return

        if len(password) < 12:
            print(
                'ADMIN_PASSWORD is shorter than 12 characters. The admin account '
                'was not created. Choose a longer password and restart.'
            )
            return

        admin = Admin(
            username=username,
            email=(os.environ.get('ADMIN_EMAIL') or '').strip() or None,
            is_active=True,
        )
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        print(f'Admin account "{username}" created from the environment.')

# Call initialization after app is set up
init_admin_user()


# Page Routes
@app.route('/')
def home():
    """Home page."""
    return render_template(
        'home.html',
        home_services=HOME_SERVICES,
        home_products=home_products(products_data),
        home_courses=home_courses(courses_data),
        home_research=home_research(research_data),
        seo=_home_seo(),
    )


@app.route('/premium')
def home_premium():
    """Legacy preview URL; the homepage is the only design."""
    return redirect(url_for('home'), code=301)


@app.route('/products')
def products():
    """Products listing page."""
    return render_template('products.html', products=products_data,
                           seo=seo_lib.page('products', jsonld=_graph(
                               seo_lib.breadcrumb_schema([('Home', '/'), ('Products', '/products')]))))


@app.route('/products/<product_id>')
def product_detail(product_id):
    """Individual product detail page."""
    product = next((p for p in products_data if p['id'] == product_id), None)
    if not product:
        return render_template('404.html', seo=_not_found_seo()), 404
    path = f'/products/{product_id}'
    description = _clip_meta(
        product.get('short_description') or product.get('description')
        or product.get('tagline') or '')
    return render_template('product_detail.html', product=product,
                           seo=seo_lib.meta(
                               title=f"{product['name']} | Humisense AI Product",
                               description=description,
                               path=path,
                               jsonld=_graph(
                                   seo_lib.breadcrumb_schema([
                                       ('Home', '/'), ('Products', '/products'),
                                       (product['name'], path)]))))


@app.route('/services')
def services():
    """Services listing page."""
    return render_template('services.html', services=services_data,
                           seo=seo_lib.page('services', jsonld=_graph(
                               seo_lib.breadcrumb_schema([('Home', '/'), ('Services', '/services')]))))


@app.route('/courses')
def courses():
    """Courses listing page."""
    return render_template('courses.html', courses=courses_data,
                           seo=seo_lib.page('courses', jsonld=_graph(
                               seo_lib.breadcrumb_schema([('Home', '/'), ('Academy', '/courses')]))))


@app.route('/courses/<course_id>')
def course_detail(course_id):
    """Individual course detail page."""
    course = next((c for c in courses_data if c['id'] == course_id), None)
    if not course:
        return render_template('404.html', seo=_not_found_seo()), 404
    path = f'/courses/{course_id}'
    description = _clip_meta(
        course.get('short_description') or course.get('description') or '')
    return render_template('course_detail.html', course=course,
                           seo=seo_lib.meta(
                               title=f"{course['name']} Course | Humisense Academy",
                               description=description,
                               path=path,
                               jsonld=_graph(
                                   seo_lib.breadcrumb_schema([
                                       ('Home', '/'), ('Academy', '/courses'),
                                       (course['name'], path)]))))


@app.route('/research')
def research():
    """Research center page."""
    return render_template('research.html', 
                         research=research_data,
                         research_areas=[
                             {'id': 'agentic_ai', 'name': 'Agentic systems', 'description': 'Where a model should decide and where a deterministic step should, and how to keep failures observable.'},
                             {'id': 'multi_agent', 'name': 'Task decomposition', 'description': 'How multi-step work splits between orchestration logic and model calls without losing recoverability.'},
                             {'id': 'generative_ai', 'name': 'Document understanding', 'description': 'Extraction from purchase orders, quotations and specification sheets, including tables and units.'},
                             {'id': 'explainable_ai', 'name': 'Evaluation', 'description': 'Scoring rules and baselines that tell you whether a change to a pipeline actually helped.'},
                             {'id': 'nlp', 'name': 'Applied architecture', 'description': 'Choosing between rules, retrieval and model calls for a given task, and documenting the limits of that choice.'},
                             {'id': 'computer_vision', 'name': 'Operational data', 'description': 'Turning unstructured operational records into values that are safe to act on.'},
                             {'id': 'ai_accessibility', 'name': 'Reliability', 'description': 'Observability, retries and review queues for pipelines that run without a person watching every step.'}
                         ],
                         seo=seo_lib.page('research', jsonld=_graph(
                             seo_lib.breadcrumb_schema([('Home', '/'), ('Research', '/research')]))))


@app.route('/about')
def about():
    """About page."""
    return render_template('about.html', team=team_data,
                           seo=seo_lib.page('about', jsonld=_graph(
                               seo_lib.organization_schema(),
                               seo_lib.web_page_schema(
                                   'AboutPage', '/about',
                                   name='About Humisense',
                                   description=seo_lib.PAGE_SEO['about']['description']),
                               seo_lib.breadcrumb_schema([('Home', '/'), ('About', '/about')]))))


@app.route('/contact', methods=['GET', 'POST'])
def contact():
    """Contact page with form."""
    form = ContactForm()
    if request.method == 'POST':
        data = {
            'name': request.form.get('name'),
            'email': request.form.get('email'),
            'phone': request.form.get('phone'),
            'company': request.form.get('company'),
            'subject': request.form.get('subject'),
            'message': request.form.get('message')
        }
        
        lead, error = FormService.submit_contact(data, request.url)
        
        if error:
            flash(error, 'error')
        else:
            flash('Thank you for your message. We have received it and will reply by email.', 'success')
        
        return redirect(url_for('contact'))
    
    return render_template('contact.html', form=form,
                           seo=seo_lib.page('contact', jsonld=_graph(
                               seo_lib.organization_schema(),
                               seo_lib.web_page_schema(
                                   'ContactPage', '/contact',
                                   name='Contact Humisense',
                                   description=seo_lib.PAGE_SEO['contact']['description']),
                               seo_lib.breadcrumb_schema([('Home', '/'), ('Contact', '/contact')]))))


# =====================================================
# SEO HELPERS
# =====================================================

def _graph(*nodes):
    """Wrap nodes in a single JSON-LD @graph document."""
    return seo_lib.graph(*nodes)


def _clip_meta(text, limit=158):
    """Fit text into a meta description without cutting mid-sentence."""
    text = ' '.join(text.split())
    if len(text) <= limit:
        return text
    window = text[:limit]
    # Prefer ending on a complete sentence.
    end = max(window.rfind('. '), window.rfind('? '), window.rfind('! '))
    if end >= limit * 0.6:
        return window[:end + 1]
    return window.rsplit(' ', 1)[0].rstrip(' ,;:.-')


def _site_nodes():
    return [seo_lib.organization_schema(), seo_lib.website_schema()]


def _home_seo():
    return seo_lib.page(
        'home',
        jsonld=_graph(*_site_nodes(), seo_lib.service_schema(
            name='AI Automation and Intelligent Business Solutions',
            description=(
                'Humisense designs and implements AI automation, AI agents, document '
                'processing and RFQ automation for businesses worldwide.'
            ),
            path='/',
            service_type='AI automation and business process automation',
            category='ProfessionalService',
        )),
    )


def _not_found_seo():
    return seo_lib.meta(
        title='Page Not Found - Humisense',
        description='The page you requested could not be found on humisense.com.',
        path='/404',
        robots='noindex, follow',
    )


# Each service page gets its own hero composition and movement, so the pages
# read as distinct rather than one template repeated ten times.
SERVICE_HERO_VARIANTS = {
    'ai-automation': 'flow',
    'ai-workflow-automation': 'flow',
    'ai-agents': 'lattice',
    'rfq-automation': 'slate',
    'quotation-automation': 'slate',
    'document-automation': 'grid',
    'sales-automation': 'flow',
    'lead-generation-automation': 'slate',
    'business-process-automation': 'flow',
    'ai-consulting': 'story',
}


def _service_page(slug):
    service = dict(SERVICES_BY_SLUG[slug])
    service['hero_variant'] = SERVICE_HERO_VARIANTS.get(slug, 'slate')
    path = '/' + slug
    faq_node = {
        '@type': 'FAQPage',
        '@id': seo_lib.canonical(path) + '#faq',
        'mainEntity': [
            {
                '@type': 'Question',
                'name': item['q'],
                'acceptedAnswer': {'@type': 'Answer', 'text': item['a']},
            }
            for item in service['faqs']
        ],
    }
    return render_template(
        'service_page.html',
        service=service,
        seo=seo_lib.meta(
            title=service['title'],
            description=service['description'],
            path=path,
            jsonld=_graph(
                seo_lib.service_schema(
                    name=service['h1'],
                    description=service['description'],
                    path=path,
                    service_type=service['eyebrow'],
                ),
                seo_lib.breadcrumb_schema([
                    ('Home', '/'), ('Services', '/services'), (service['eyebrow'], path),
                ]),
                faq_node,
            ),
        ),
    )


# Industries lead with different compositions: the document-heavy ones show a
# pipeline, the commercial ones show the sales lattice.
INDUSTRY_HERO_VARIANTS = {
    'manufacturing': 'flow',
    'industrial-distribution': 'slate',
    'wholesale': 'showcase',
    'b2b-businesses': 'lattice',
    'professional-services': 'story',
    'small-businesses': 'grid',
}


def _industry_page(slug):
    industry = dict(INDUSTRIES_BY_SLUG[slug])
    industry['hero_variant'] = INDUSTRY_HERO_VARIANTS.get(slug, 'slate')
    path = f'/industries/{slug}'
    faq_node = {
        '@type': 'FAQPage',
        '@id': seo_lib.canonical(path) + '#faq',
        'mainEntity': [
            {
                '@type': 'Question',
                'name': item['q'],
                'acceptedAnswer': {'@type': 'Answer', 'text': item['a']},
            }
            for item in industry['faqs']
        ],
    }
    return render_template(
        'industry_page.html',
        industry=industry,
        other_industries=[i for i in INDUSTRIES if i['slug'] != slug],
        seo=seo_lib.meta(
            title=industry['title'],
            description=industry['description'],
            path=path,
            jsonld=_graph(
                seo_lib.service_schema(
                    name=industry['h1'],
                    description=industry['description'],
                    path=path,
                    service_type=f"AI automation for {industry['eyebrow']}",
                ),
                seo_lib.breadcrumb_schema([
                    ('Home', '/'), ('Industries', '/industries'), (industry['eyebrow'], path),
                ]),
                faq_node,
            ),
        ),
    )


# =====================================================
# SERVICE LANDING PAGES
# =====================================================

def _register_service_routes():
    """Register one explicit route per service so each slug has its own endpoint."""
    for service in SERVICES:
        slug = service['slug']
        endpoint = slug.replace('-', '_')

        def view(_slug=slug):
            return _service_page(_slug)

        app.add_url_rule('/' + slug, endpoint, view, methods=['GET'])


_register_service_routes()


# =====================================================
# INDUSTRY PAGES
# =====================================================

@app.route('/industries')
def industries():
    hub = dict(industry_hub(), hero_variant='lattice')
    return render_template(
        'hub_page.html', hub=hub,
        seo=seo_lib.page('industries', jsonld=_graph(
            seo_lib.breadcrumb_schema([('Home', '/'), ('Industries', '/industries')]),
            {
                '@type': 'FAQPage',
                '@id': seo_lib.canonical('/industries') + '#faq',
                'mainEntity': [
                    {'@type': 'Question', 'name': f['q'],
                     'acceptedAnswer': {'@type': 'Answer', 'text': f['a']}}
                    for f in hub['faqs']
                ],
            },
        )),
    )


@app.route('/industries/<slug>')
def industry_page(slug):
    if slug not in INDUSTRIES_BY_SLUG:
        return render_template('404.html', seo=_not_found_seo()), 404
    return _industry_page(slug)


# =====================================================
# RESOURCE CENTRE, BLOG, FAQS, CASE STUDIES
# =====================================================

@app.route('/resources')
def resources():
    hub = dict(resources_hub(), hero_variant='data')
    return render_template(
        'hub_page.html', hub=hub,
        seo=seo_lib.page('resources', jsonld=_graph(
            seo_lib.breadcrumb_schema([('Home', '/'), ('Resources', '/resources')]),
        )),
    )


@app.route('/blog')
def blog():
    return render_template(
        'blog_index.html', articles=ARTICLES,
        seo=seo_lib.page('blog', jsonld=_graph(
            seo_lib.breadcrumb_schema([('Home', '/'), ('Blog', '/blog')]),
            {
                '@type': 'CollectionPage',
                '@id': seo_lib.canonical('/blog'),
                'name': 'AI Automation Blog',
                'description': seo_lib.PAGE_SEO['blog']['description'],
                'hasPart': [
                    {'@type': 'Article', 'headline': a['title'],
                     'url': seo_lib.canonical('/blog/' + a['slug'])}
                    for a in ARTICLES
                ],
            },
        )),
    )


@app.route('/blog/<slug>')
def blog_article(slug):
    article = ARTICLES_BY_SLUG.get(slug)
    if not article:
        return render_template('404.html', seo=_not_found_seo()), 404
    path = f'/blog/{slug}'
    return render_template(
        'blog_article.html',
        article=article,
        related_articles=ARTICLES_BY_SLUG,
        seo=seo_lib.meta(
            title=f"{article['title']} | Humisense",
            description=article['description'],
            path=path,
            og_type='article',
            published=article['published'],
            modified=article.get('updated'),
            jsonld=_graph(
                seo_lib.article_schema(article, path),
                seo_lib.breadcrumb_schema([
                    ('Home', '/'), ('Blog', '/blog'), (article['title'], path),
                ]),
            ),
        ),
    )


@app.route('/faqs')
def faqs():
    groups = []
    for group in FAQ_GROUPS:
        anchor = group['group'].lower().replace(' ', '-').replace(',', '').replace('&', 'and')
        groups.append({
            'group': group['group'],
            'anchor': anchor,
            'faqs': group['faqs'],
        })
    faq_node = {
        '@type': 'FAQPage',
        '@id': seo_lib.canonical('/faqs') + '#faq',
        'mainEntity': [
            {'@type': 'Question', 'name': faq['q'],
             'acceptedAnswer': {'@type': 'Answer', 'text': faq['a']}}
            for faq in ALL_FAQS
        ],
    }
    return render_template(
        'faqs_page.html', groups=groups,
        seo=seo_lib.page('faqs', jsonld=_graph(
            seo_lib.breadcrumb_schema([('Home', '/'), ('FAQs', '/faqs')]),
            faq_node,
        )),
    )


@app.route('/case-studies')
def case_studies():
    return render_template(
        'case_studies_page.html', studies=CASE_STUDIES,
        seo=seo_lib.page('case_studies', jsonld=_graph(
            seo_lib.breadcrumb_schema([('Home', '/'), ('Case studies', '/case-studies')]),
        )),
    )


# =====================================================
# LEGAL PAGES
# =====================================================

@app.route('/privacy')
def privacy():
    return render_template(
        'legal_page.html', legal=LEGAL_PAGES['privacy'], site_email=seo_lib.SITE['email'],
        seo=seo_lib.page('privacy', jsonld=_graph(
            seo_lib.breadcrumb_schema([('Home', '/'), ('Privacy Policy', '/privacy')]),
        )),
    )


@app.route('/terms')
def terms():
    return render_template(
        'legal_page.html', legal=LEGAL_PAGES['terms'], site_email=seo_lib.SITE['email'],
        seo=seo_lib.page('terms', jsonld=_graph(
            seo_lib.breadcrumb_schema([('Home', '/'), ('Terms of Service', '/terms')]),
        )),
    )


@app.route('/cookies')
def cookies():
    return render_template(
        'legal_page.html', legal=LEGAL_PAGES['cookies'], site_email=seo_lib.SITE['email'],
        seo=seo_lib.page('cookies', jsonld=_graph(
            seo_lib.breadcrumb_schema([('Home', '/'), ('Cookie Policy', '/cookies')]),
        )),
    )


# API Routes
@app.route('/api/newsletter', methods=['POST'])
def subscribe_newsletter():
    """Newsletter subscription endpoint."""
    email = request.form.get('email') or (request.json.get('email') if request.is_json else None)
    
    if not email:
        return jsonify({'success': False, 'message': 'Email is required'}), 400
    
    data = {'email': email}
    lead, error = FormService.submit_newsletter(data, request.url)
    
    if error:
        return jsonify({'success': False, 'message': error}), 400
    
    return jsonify({'success': True, 'message': 'Successfully subscribed!'})


@app.route('/api/contact', methods=['POST'])
def api_contact():
    """Contact form submission endpoint."""
    data = {}
    
    if request.is_json:
        data = request.json
    else:
        data = {
            'name': request.form.get('name'),
            'email': request.form.get('email'),
            'phone': request.form.get('phone'),
            'company': request.form.get('company'),
            'subject': request.form.get('subject'),
            'message': request.form.get('message')
        }
    
    # Validate required fields
    if not data.get('name'):
        return jsonify({'success': False, 'message': 'Name is required'}), 400
    if not data.get('email'):
        return jsonify({'success': False, 'message': 'Email is required'}), 400
    if not data.get('message'):
        return jsonify({'success': False, 'message': 'Message is required'}), 400
    
    lead, error = FormService.submit_contact(data, request.url)
    
    if error:
        return jsonify({'success': False, 'message': error}), 400
    
    return jsonify({'success': True, 'message': 'Thank you for your message. We have received it and will reply by email.'})


@app.route('/api/enroll', methods=['POST'])
def enroll_course():
    """Course enrollment endpoint."""
    data = {}
    
    if request.is_json:
        data = request.json
    else:
        data = {
            'name': request.form.get('name'),
            'email': request.form.get('email'),
            'phone': request.form.get('phone'),
            'company': request.form.get('company'),
            'course_id': request.form.get('course_id'),
            'experience_level': request.form.get('experience_level'),
            'goals': request.form.get('goals')
        }
    
    lead, error = FormService.submit_enrollment(data, request.url)
    
    if error:
        return jsonify({'success': False, 'message': error}), 400
    
    return jsonify({'success': True, 'message': 'Enrollment submitted! We will contact you shortly.'})


@app.route('/api/research', methods=['POST'])
def submit_research():
    """Research submission endpoint."""
    data = {}
    
    if request.is_json:
        data = request.json
    else:
        data = {
            'title': request.form.get('title'),
            'authors': request.form.get('authors'),
            'email': request.form.get('email'),
            'institution': request.form.get('institution'),
            'research_area': request.form.get('research_area'),
            'abstract': request.form.get('abstract'),
            'keywords': request.form.get('keywords')
        }
    
    lead, error = FormService.submit_research(data, request.url)
    
    if error:
        return jsonify({'success': False, 'message': error}), 400
    
    return jsonify({'success': True, 'message': 'Research submitted successfully!'})


@app.route('/api/demo', methods=['POST'])
def request_demo():
    """Demo request endpoint."""
    data = {}
    
    if request.is_json:
        data = request.json
    else:
        data = {
            'name': request.form.get('name'),
            'email': request.form.get('email'),
            'company': request.form.get('company'),
            'phone': request.form.get('phone'),
            'product': request.form.get('product'),
            'use_case': request.form.get('use_case'),
            'preferred_time': request.form.get('preferred_time')
        }
    
    lead, error = FormService.submit_demo(data, request.url)
    
    if error:
        return jsonify({'success': False, 'message': error}), 400
    
    return jsonify({'success': True, 'message': 'Demo request submitted! We will contact you shortly.'})


# Sitemap, robots and SEO infrastructure
@app.route('/sitemap.xml')
def sitemap():
    """Generate sitemap.xml covering every public, indexable page."""
    from flask import Response
    from datetime import date

    today = date.today().isoformat()

    import os
    from flask import current_app

    def mtime(template):
        """Real last-modified date from the template that renders the page."""
        path = os.path.join(current_app.template_folder, template)
        try:
            return date.fromtimestamp(os.path.getmtime(path)).isoformat()
        except OSError:
            return today

    def entry(path, priority, changefreq='monthly', lastmod=None):
        return (f'  <url>\n    <loc>{seo_lib.canonical(path)}</loc>\n'
                f'    <lastmod>{lastmod or today}</lastmod>\n'
                f'    <changefreq>{changefreq}</changefreq>\n'
                f'    <priority>{priority}</priority>\n  </url>\n')

    xml = ['<?xml version="1.0" encoding="UTF-8"?>\n',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n']

    xml.append(entry('/', '1.0', 'weekly', mtime('home.html')))
    for endpoint, priority, template in [
        ('services', '0.9', 'services.html'),
        ('industries', '0.9', 'services.html'),
        ('contact', '0.9', 'contact.html'),
        ('faqs', '0.8', 'faqs_page.html'),
        ('resources', '0.8', 'hub_page.html'),
        ('blog', '0.8', 'blog_index.html'),
        ('case_studies', '0.7', 'case_studies_page.html'),
        ('about', '0.7', 'about.html'),
        ('products', '0.6', 'products.html'),
        ('courses', '0.6', 'courses.html'),
        ('research', '0.6', 'research.html'),
    ]:
        xml.append(entry(seo_lib.PAGE_SEO[endpoint]['path'], priority, 'weekly',
                         mtime(template)))

    for service in SERVICES:
        xml.append(entry('/' + service['slug'], '0.9', 'monthly',
                         mtime('service_page.html')))
    for industry in INDUSTRIES:
        xml.append(entry(f"/industries/{industry['slug']}", '0.8', 'monthly',
                         mtime('industry_page.html')))
    for article in ARTICLES:
        xml.append(entry(f"/blog/{article['slug']}", '0.7', 'monthly',
                         article.get('updated') or article['published']))
    for product in products_data:
        xml.append(entry(f"/products/{product['id']}", '0.6', 'monthly',
                         mtime('product_detail.html')))
    for course in courses_data:
        xml.append(entry(f"/courses/{course['id']}", '0.6', 'monthly',
                         mtime('course_detail.html')))

    for endpoint in ('privacy', 'terms', 'cookies'):
        xml.append(entry(seo_lib.PAGE_SEO[endpoint]['path'], '0.3', 'yearly',
                         mtime('legal_page.html')))

    xml.append('</urlset>')
    return Response(''.join(xml), mimetype='application/xml')


@app.route('/robots.txt')
def robots_txt():
    """Serve robots.txt with explicit rules for search and AI crawlers."""
    from flask import Response
    base = seo_lib.BASE_URL
    lines = [
        '# robots.txt for humisense.com',
        '',
        '# Search engines',
        'User-agent: *',
        'Allow: /',
        'Disallow: /admin/',
        'Disallow: /api/',
        '',
        '# OpenAI search crawler (ChatGPT Search)',
        'User-agent: OAI-SearchBot',
        'Allow: /',
        'Disallow: /admin/',
        'Disallow: /api/',
        '',
        '# Perplexity',
        'User-agent: PerplexityBot',
        'Allow: /',
        'Disallow: /admin/',
        'Disallow: /api/',
        '',
        '# Google',
        'User-agent: Googlebot',
        'Allow: /',
        'Disallow: /admin/',
        '',
        '# Bing / Copilot',
        'User-agent: Bingbot',
        'Allow: /',
        'Disallow: /admin/',
        '',
        '# Block training-only crawlers that add no discovery value',
        'User-agent: CCBot',
        'Disallow: /',
        '',
        f'Sitemap: {base}/sitemap.xml',
        '',
    ]
    return Response('\n'.join(lines), mimetype='text/plain')


@app.context_processor
def inject_globals():
    return {'current_year': datetime.now(timezone.utc).year}


@app.after_request
def add_seo_headers(response):
    """Add security and caching headers to every response."""
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    response.headers.setdefault(
        'Permissions-Policy', 'geolocation=(), microphone=(), camera=()')
    if request.is_secure:
        response.headers.setdefault(
            'Strict-Transport-Security', 'max-age=31536000; includeSubDomains')

    # Content Security Policy.
    #
    # Enforced directives are the ones the existing markup already satisfies:
    # no plugins, no <base> rewriting, forms post to this origin, images come
    # from this origin, data: URIs or https. Those cost nothing to lock down and
    # remove whole classes of injection: object embedding, foreign framing,
    # off-site form targets, base-tag hijacking.
    #
    # script-src and style-src must be stated explicitly. Omitting them does
    # not disable them: they fall back to default-src 'self' and block every
    # inline <script>, inline style attribute and CSS custom property the
    # templates rely on (theme/js class, csrfToken, GTM, hero and workflow
    # positioning). They carry 'unsafe-inline' until that inline code moves to
    # external files; then switch to nonces or hashes and drop it.
    _csp_enforced = (
        "default-src 'self'; "
        "base-uri 'self'; "
        "object-src 'none'; "
        "frame-ancestors 'self'; "
        "form-action 'self'; "
        "img-src 'self' data: https:; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "connect-src 'self' https://www.google-analytics.com "
        "https://region1.google-analytics.com; "
        "frame-src 'self' https://www.googletagmanager.com; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' "
        "https://www.googletagmanager.com https://cdn.tailwindcss.com "
        "https://cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com "
        "https://cdnjs.cloudflare.com; "
        "manifest-src 'self'; "
        "upgrade-insecure-requests"
    )
    _csp_report_only = (
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' "
        "https://www.googletagmanager.com https://cdn.tailwindcss.com "
        "https://cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com "
        "https://cdnjs.cloudflare.com"
    )
    response.headers.setdefault('Content-Security-Policy', _csp_enforced)
    response.headers.setdefault(
        'Content-Security-Policy-Report-Only', _csp_report_only)
    if request.endpoint not in ('static', 'sitemap', 'robots_txt'):
        response.headers.setdefault('X-Robots-Tag', 'index, follow')
    if request.endpoint == 'static':
        # Fingerprinted assets (images, fonts) never change under the same URL,
        # so they can be cached indefinitely. Stylesheets and scripts are
        # referenced without a content hash, so an immutable year-long cache
        # would pin visitors to whatever version they first downloaded and
        # later CSS fixes would never reach them. Those revalidate instead,
        # which costs a 304 rather than a full download.
        ext = request.path.rsplit('.', 1)[-1].lower() if '.' in request.path else ''
        if ext in ('css', 'js'):
            response.headers['Cache-Control'] = 'public, max-age=0, must-revalidate'
        else:
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    elif request.endpoint in ('sitemap', 'robots_txt'):
        response.headers['Cache-Control'] = 'public, max-age=3600'
    return response


@app.before_request
def enforce_canonical_host():
    """Consolidate www and alternate hosts onto the canonical https host."""
    host = request.host.split(':')[0].lower()
    if host.startswith('www.'):
        target = seo_lib.BASE_URL + request.full_path.rstrip('?')
        return redirect(target, code=301)
    if request.headers.get('X-Forwarded-Proto') == 'http':
        return redirect(seo_lib.BASE_URL + request.full_path.rstrip('?'), code=301)
    return None


# Error handlers
@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html', seo=_not_found_seo()), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html', seo=seo_lib.meta(
        title='Server Error - Humisense',
        description='A temporary server error occurred on humisense.com.',
        path='/500',
        robots='noindex, nofollow',
    )), 500


# Shell context
@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'Contact': Contact,
        'Newsletter': Newsletter,
        'CourseEnrollment': CourseEnrollment,
        'ResearchSubmission': ResearchSubmission
    }


# =====================================================
# ADMIN ROUTES
# =====================================================

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """Admin login page."""
    if 'admin_id' in session:
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

        locked_for = login_throttle.is_locked(username)
        if locked_for:
            minutes = max(1, locked_for // 60)
            security_log.warning(
                'login_locked username=%s ip=%s retry_in=%ss',
                username, _client_ip(), locked_for)
            flash(f'Too many failed attempts. Try again in {minutes} minute(s).', 'error')
            return render_template('admin/login.html'), 429

        admin = Admin.query.filter_by(username=username, is_active=True).first()

        # Always run a hash comparison, even for an unknown username, so the
        # response time does not reveal which accounts exist.
        stored = admin.password_hash if admin else _DUMMY_HASH
        password_ok = check_password_hash(stored, password) if password else False

        if admin and password_ok:
            login_throttle.record_success(username)
            session.clear()
            session['admin_id'] = admin.id
            session['admin_username'] = admin.username
            session.permanent = True
            admin.last_login = datetime.now(timezone.utc)
            db.session.commit()
            security_log.info(
                'login_success username=%s ip=%s', admin.username, _client_ip())
            flash('Welcome to the admin panel!', 'success')
            return redirect(url_for('admin_dashboard'))

        login_throttle.record_failure(username)
        security_log.warning(
            'login_failed username=%s ip=%s', username, _client_ip())
        flash('Invalid username or password', 'error')

    return render_template('admin/login.html')


@app.route('/admin/logout')
def admin_logout():
    """Admin logout."""
    if session.get('admin_username'):
        security_log.info('logout username=%s ip=%s',
                          session.get('admin_username'), _client_ip())
    session.pop('admin_id', None)
    session.pop('admin_username', None)
    flash('You have been logged out', 'info')
    return redirect(url_for('admin_login'))


@app.route('/admin')
@admin_required
def admin_dashboard():
    """Admin dashboard."""
    # Get counts
    products_count = len(products_data)
    services_count = len(services_data)
    courses_count = len(courses_data)
    research_count = len(research_data)
    testimonials_count = len(testimonials_data)
    contacts_count = Contact.query.count()
    newsletter_count = Newsletter.query.count()
    enrollments_count = CourseEnrollment.query.count()
    research_submissions_count = ResearchSubmission.query.count()
    unread_leads_count = Lead.query.filter_by(is_archived=False, is_read=False).count()
    
    # Get recent contacts
    recent_contacts = Contact.query.order_by(Contact.created_at.desc()).limit(5).all()
    
    return render_template('admin/dashboard.html',
                         products_count=products_count,
                         services_count=services_count,
                         courses_count=courses_count,
                         research_count=research_count,
                         testimonials_count=testimonials_count,
                         contacts_count=contacts_count,
                         newsletter_count=newsletter_count,
                         enrollments_count=enrollments_count,
                         research_submissions_count=research_submissions_count,
                         recent_contacts=recent_contacts,
                         unread_leads_count=unread_leads_count)


# =====================================================
# ADMIN: LEADS MANAGEMENT
# =====================================================

@app.route('/admin/leads')
@admin_required
def admin_leads():
    """List all leads with filtering and search."""
    # Get query parameters
    page = request.args.get('page', 1, type=int)
    per_page = 20
    form_type = request.args.get('form_type', '')
    status = request.args.get('status', '')
    search = request.args.get('search', '')
    archived = request.args.get('archived', 'false').lower() == 'true'
    
    # Build query
    query = Lead.query
    
    if form_type:
        query = query.filter(Lead.form_type == form_type)
    
    if status:
        query = query.filter(Lead.status == status)
    
    if search:
        search_term = f'%{search}%'
        query = query.filter(
            db.or_(
                Lead.name.ilike(search_term),
                Lead.email.ilike(search_term),
                Lead.company.ilike(search_term),
                Lead.message.ilike(search_term)
            )
        )
    
    if archived:
        query = query.filter(Lead.is_archived == True)
    else:
        query = query.filter(Lead.is_archived == False)
    
    # Order by newest first
    query = query.order_by(Lead.created_at.desc())
    
    # Paginate
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    leads = pagination.items
    
    # Stats
    total_leads = Lead.query.filter_by(is_archived=False).count()
    unread_leads = Lead.query.filter_by(is_archived=False, is_read=False).count()
    new_leads = Lead.query.filter_by(is_archived=False, status='new').count()
    
    # Count by form type
    contact_count = Lead.query.filter_by(form_type='contact', is_archived=False).count()
    newsletter_count = Lead.query.filter_by(form_type='newsletter', is_archived=False).count()
    enrollment_count = Lead.query.filter_by(form_type='enrollment', is_archived=False).count()
    demo_count = Lead.query.filter_by(form_type='demo', is_archived=False).count()
    research_count = Lead.query.filter_by(form_type='research', is_archived=False).count()
    masterclass_count = Lead.query.filter_by(form_type='masterclass', is_archived=False).count()
    
    return render_template('admin/leads.html',
                         leads=leads,
                         pagination=pagination,
                         total_leads=total_leads,
                         unread_leads=unread_leads,
                         new_leads=new_leads,
                         contact_count=contact_count,
                         newsletter_count=newsletter_count,
                         enrollment_count=enrollment_count,
                         demo_count=demo_count,
                         research_count=research_count,
                         masterclass_count=masterclass_count,
                         current_form_type=form_type,
                         current_status=status,
                         current_search=search,
                         show_archived=archived)


@app.route('/admin/leads/<int:lead_id>')
@admin_required
def admin_lead_detail(lead_id):
    """View lead details."""
    lead = Lead.query.get_or_404(lead_id)
    
    # Mark as read
    if not lead.is_read:
        lead.is_read = True
        db.session.commit()
    
    return render_template('admin/lead_detail.html', lead=lead)


@app.route('/admin/leads/<int:lead_id>/status', methods=['POST'])
@admin_required
def admin_lead_status(lead_id):
    """Update lead status."""
    lead = Lead.query.get_or_404(lead_id)
    lead.status = request.form.get('status', 'new')
    db.session.commit()
    flash('Lead status updated!', 'success')
    return redirect(url_for('admin_lead_detail', lead_id=lead_id))


@app.route('/admin/leads/<int:lead_id>/archive', methods=['POST'])
@admin_required
def admin_lead_archive(lead_id):
    """Archive lead."""
    lead = Lead.query.get_or_404(lead_id)
    lead.is_archived = True
    lead.status = 'archived'
    db.session.commit()
    flash('Lead archived!', 'success')
    return redirect(url_for('admin_leads'))


@app.route('/admin/leads/<int:lead_id>/unarchive', methods=['POST'])
@admin_required
def admin_lead_unarchive(lead_id):
    """Unarchive lead."""
    lead = Lead.query.get_or_404(lead_id)
    lead.is_archived = False
    lead.status = 'new'
    db.session.commit()
    flash('Lead restored!', 'success')
    return redirect(url_for('admin_leads', archived='true'))


@app.route('/admin/leads/<int:lead_id>/delete', methods=['POST'])
@admin_required
def admin_lead_delete(lead_id):
    """Delete lead."""
    lead = Lead.query.get_or_404(lead_id)
    db.session.delete(lead)
    db.session.commit()
    flash('Lead deleted!', 'success')
    return redirect(url_for('admin_leads'))


@app.route('/admin/leads/<int:lead_id>/notes', methods=['POST'])
@admin_required
def admin_lead_notes(lead_id):
    """Update lead notes."""
    lead = Lead.query.get_or_404(lead_id)
    lead.notes = request.form.get('notes', '')
    db.session.commit()
    flash('Notes updated!', 'success')
    return redirect(url_for('admin_lead_detail', lead_id=lead_id))


@app.route('/admin/leads/export')
@admin_required
def admin_leads_export():
    """Export leads to CSV."""
    import csv
    from io import StringIO
    from flask import Response
    
    leads = Lead.query.filter_by(is_archived=False).order_by(Lead.created_at.desc()).all()
    
    output = StringIO()
    writer = csv.writer(output)
    
    # Header
    writer.writerow(['ID', 'Form Type', 'Name', 'Email', 'Phone', 'Company', 'Message', 'Status', 'Created At', 'Source Page', 'IP Address'])
    
    # Data
    for lead in leads:
        writer.writerow([
            lead.id,
            lead.form_type,
            lead.name or '',
            lead.email,
            lead.phone or '',
            lead.company or '',
            lead.message or '',
            lead.status,
            lead.created_at.strftime('%Y-%m-%d %H:%M'),
            lead.source_page or '',
            lead.ip_address or ''
        ])
    
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=leads.csv'}
    )


@app.route('/admin/leads/mark-all-read', methods=['POST'])
@admin_required
def admin_leads_mark_all_read():
    """Mark all leads as read."""
    Lead.query.filter_by(is_archived=False, is_read=False).update({'is_read': True})
    db.session.commit()
    flash('All leads marked as read!', 'success')
    return redirect(url_for('admin_leads'))


# =====================================================
# ADMIN: FORM LOGS
# =====================================================

@app.route('/admin/logs')
@admin_required
def admin_logs():
    """View form submission logs."""
    page = request.args.get('page', 1, type=int)
    per_page = 50
    form_type = request.args.get('form_type', '')
    action = request.args.get('action', '')
    
    query = FormLog.query
    
    if form_type:
        query = query.filter(FormLog.form_type == form_type)
    
    if action:
        query = query.filter(FormLog.action == action)
    
    query = query.order_by(FormLog.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    logs = pagination.items
    
    return render_template('admin/logs.html',
                         logs=logs,
                         pagination=pagination,
                         current_form_type=form_type,
                         current_action=action)


# =====================================================
# ADMIN: PRODUCTS MANAGEMENT
# =====================================================

@app.route('/admin/products')
@admin_required
def admin_products():
    """List all products."""
    return render_template('admin/products.html', products=products_data)


@app.route('/admin/products/add', methods=['GET', 'POST'])
@admin_required
def admin_product_add():
    """Add new product."""
    if request.method == 'POST':
        new_product = {
            'id': request.form.get('id'),
            'name': request.form.get('name'),
            'tagline': request.form.get('tagline'),
            'description': request.form.get('description'),
            'category': request.form.get('category'),
            'icon': request.form.get('icon', 'box'),
            'color': request.form.get('color', '#6366F1'),
            'features': [f.strip() for f in request.form.get('features', '').split('\n') if f.strip()],
            'benefits': [b.strip() for b in request.form.get('benefits', '').split('\n') if b.strip()],
            'use_cases': [],
            'api_example': {
                'endpoint': request.form.get('api_endpoint', ''),
                'method': 'POST',
                'code': request.form.get('api_code', '')
            },
            'pricing': request.form.get('pricing')
        }
        
        # Parse use cases
        use_case_titles = request.form.getlist('use_case_title')
        use_case_descs = request.form.getlist('use_case_desc')
        for i, title in enumerate(use_case_titles):
            if title.strip():
                new_product['use_cases'].append({
                    'title': title.strip(),
                    'description': use_case_descs[i].strip() if i < len(use_case_descs) else ''
                })
        
        products_data.append(new_product)
        save_json_data('products', products_data)
        flash('Product added successfully!', 'success')
        return redirect(url_for('admin_products'))
    
    return render_template('admin/product_edit.html', product=None, action='Add')


@app.route('/admin/products/edit/<product_id>', methods=['GET', 'POST'])
@admin_required
def admin_product_edit(product_id):
    """Edit product."""
    product = next((p for p in products_data if p['id'] == product_id), None)
    if not product:
        flash('Product not found', 'error')
        return redirect(url_for('admin_products'))
    
    if request.method == 'POST':
        product['name'] = request.form.get('name')
        product['tagline'] = request.form.get('tagline')
        product['description'] = request.form.get('description')
        product['category'] = request.form.get('category')
        product['icon'] = request.form.get('icon', 'box')
        product['color'] = request.form.get('color', '#6366F1')
        product['features'] = [f.strip() for f in request.form.get('features', '').split('\n') if f.strip()]
        product['benefits'] = [b.strip() for b in request.form.get('benefits', '').split('\n') if b.strip()]
        product['pricing'] = request.form.get('pricing')
        product['api_example'] = {
            'endpoint': request.form.get('api_endpoint', ''),
            'method': 'POST',
            'code': request.form.get('api_code', '')
        }
        
        # Parse use cases
        use_cases = []
        use_case_titles = request.form.getlist('use_case_title')
        use_case_descs = request.form.getlist('use_case_desc')
        for i, title in enumerate(use_case_titles):
            if title.strip():
                use_cases.append({
                    'title': title.strip(),
                    'description': use_case_descs[i].strip() if i < len(use_case_descs) else ''
                })
        product['use_cases'] = use_cases
        
        save_json_data('products', products_data)
        flash('Product updated successfully!', 'success')
        return redirect(url_for('admin_products'))
    
    return render_template('admin/product_edit.html', product=product, action='Edit')


@app.route('/admin/products/delete/<product_id>', methods=['POST'])
@admin_required
def admin_product_delete(product_id):
    """Delete product."""
    global products_data
    products_data = [p for p in products_data if p['id'] != product_id]
    save_json_data('products', products_data)
    flash('Product deleted successfully!', 'success')
    return redirect(url_for('admin_products'))


# =====================================================
# ADMIN: SERVICES MANAGEMENT
# =====================================================

@app.route('/admin/services')
@admin_required
def admin_services():
    """List all services."""
    return render_template('admin/services.html', services=services_data)


@app.route('/admin/services/add', methods=['GET', 'POST'])
@admin_required
def admin_service_add():
    """Add new service."""
    if request.method == 'POST':
        new_service = {
            'id': request.form.get('id'),
            'name': request.form.get('name'),
            'icon': request.form.get('icon', 'settings'),
            'color': request.form.get('color', '#6366F1'),
            'short_description': request.form.get('short_description'),
            'description': request.form.get('description'),
            'features': [f.strip() for f in request.form.get('features', '').split('\n') if f.strip()],
            'technologies': [t.strip() for t in request.form.get('technologies', '').split(',') if t.strip()],
            'starting_price': request.form.get('starting_price')
        }
        
        services_data.append(new_service)
        save_json_data('services', services_data)
        flash('Service added successfully!', 'success')
        return redirect(url_for('admin_services'))
    
    return render_template('admin/service_edit.html', service=None, action='Add')


@app.route('/admin/services/edit/<service_id>', methods=['GET', 'POST'])
@admin_required
def admin_service_edit(service_id):
    """Edit service."""
    service = next((s for s in services_data if s['id'] == service_id), None)
    if not service:
        flash('Service not found', 'error')
        return redirect(url_for('admin_services'))
    
    if request.method == 'POST':
        service['name'] = request.form.get('name')
        service['icon'] = request.form.get('icon', 'settings')
        service['color'] = request.form.get('color', '#6366F1')
        service['short_description'] = request.form.get('short_description')
        service['description'] = request.form.get('description')
        service['features'] = [f.strip() for f in request.form.get('features', '').split('\n') if f.strip()]
        service['technologies'] = [t.strip() for t in request.form.get('technologies', '').split(',') if t.strip()]
        service['starting_price'] = request.form.get('starting_price')
        
        save_json_data('services', services_data)
        flash('Service updated successfully!', 'success')
        return redirect(url_for('admin_services'))
    
    return render_template('admin/service_edit.html', service=service, action='Edit')


@app.route('/admin/services/delete/<service_id>', methods=['POST'])
@admin_required
def admin_service_delete(service_id):
    """Delete service."""
    global services_data
    services_data = [s for s in services_data if s['id'] != service_id]
    save_json_data('services', services_data)
    flash('Service deleted successfully!', 'success')
    return redirect(url_for('admin_services'))


# =====================================================
# ADMIN: COURSES MANAGEMENT
# =====================================================

@app.route('/admin/courses')
@admin_required
def admin_courses():
    """List all courses."""
    return render_template('admin/courses.html', courses=courses_data)


@app.route('/admin/courses/add', methods=['GET', 'POST'])
@admin_required
def admin_course_add():
    """Add new course."""
    if request.method == 'POST':
        new_course = {
            'id': request.form.get('id'),
            'name': request.form.get('name'),
            'icon': request.form.get('icon', 'book'),
            'color': request.form.get('color', '#6366F1'),
            'level': request.form.get('level'),
            'duration': request.form.get('duration'),
            'modules': int(request.form.get('modules', 1)),
            'description': request.form.get('description'),
            'outcomes': [o.strip() for o in request.form.get('outcomes', '').split('\n') if o.strip()],
            'curriculum': []
        }
        
        # Parse curriculum
        module_nums = request.form.getlist('module_num')
        module_titles = request.form.getlist('module_title')
        module_topics_list = request.form.getlist('module_topics')
        
        for i, num in enumerate(module_nums):
            if module_titles[i].strip():
                topics = [t.strip() for t in module_topics_list[i].split('\n') if t.strip()] if i < len(module_topics_list) else []
                new_course['curriculum'].append({
                    'module': int(num) if num else i + 1,
                    'title': module_titles[i].strip(),
                    'topics': topics
                })
        
        courses_data.append(new_course)
        save_json_data('courses', courses_data)
        flash('Course added successfully!', 'success')
        return redirect(url_for('admin_courses'))
    
    return render_template('admin/course_edit.html', course=None, action='Add')


@app.route('/admin/courses/edit/<course_id>', methods=['GET', 'POST'])
@admin_required
def admin_course_edit(course_id):
    """Edit course."""
    course = next((c for c in courses_data if c['id'] == course_id), None)
    if not course:
        flash('Course not found', 'error')
        return redirect(url_for('admin_courses'))
    
    if request.method == 'POST':
        course['name'] = request.form.get('name')
        course['icon'] = request.form.get('icon', 'book')
        course['color'] = request.form.get('color', '#6366F1')
        course['level'] = request.form.get('level')
        course['duration'] = request.form.get('duration')
        course['modules'] = int(request.form.get('modules', len(course.get('curriculum', []))))
        course['description'] = request.form.get('description')
        course['outcomes'] = [o.strip() for o in request.form.get('outcomes', '').split('\n') if o.strip()]
        
        # Parse curriculum
        curriculum = []
        module_nums = request.form.getlist('module_num')
        module_titles = request.form.getlist('module_title')
        module_topics_list = request.form.getlist('module_topics')
        
        for i, num in enumerate(module_nums):
            if module_titles[i].strip():
                topics = [t.strip() for t in module_topics_list[i].split('\n') if t.strip()] if i < len(module_topics_list) else []
                curriculum.append({
                    'module': int(num) if num else i + 1,
                    'title': module_titles[i].strip(),
                    'topics': topics
                })
        course['curriculum'] = curriculum
        
        save_json_data('courses', courses_data)
        flash('Course updated successfully!', 'success')
        return redirect(url_for('admin_courses'))
    
    return render_template('admin/course_edit.html', course=course, action='Edit')


@app.route('/admin/courses/delete/<course_id>', methods=['POST'])
@admin_required
def admin_course_delete(course_id):
    """Delete course."""
    global courses_data
    courses_data = [c for c in courses_data if c['id'] != course_id]
    save_json_data('courses', courses_data)
    flash('Course deleted successfully!', 'success')
    return redirect(url_for('admin_courses'))


# =====================================================
# ADMIN: RESEARCH MANAGEMENT
# =====================================================

@app.route('/admin/research')
@admin_required
def admin_research():
    """List all research papers."""
    return render_template('admin/research.html', research=research_data)


@app.route('/admin/research/add', methods=['GET', 'POST'])
@admin_required
def admin_research_add():
    """Add new research paper."""
    if request.method == 'POST':
        authors_list = [a.strip() for a in request.form.get('authors', '').split(',') if a.strip()]
        new_research = {
            'id': request.form.get('id'),
            'title': request.form.get('title'),
            'authors': authors_list,
            'institution': request.form.get('institution'),
            'year': int(request.form.get('year')),
            'abstract': request.form.get('abstract'),
            'keywords': [k.strip() for k in request.form.get('keywords', '').split(',') if k.strip()],
            'research_area': request.form.get('research_area'),
            'pdf_url': request.form.get('pdf_url', '#'),
            'citation': request.form.get('citation')
        }
        
        research_data.append(new_research)
        save_json_data('research', research_data)
        flash('Research paper added successfully!', 'success')
        return redirect(url_for('admin_research'))
    
    return render_template('admin/research_edit.html', paper=None, action='Add')


@app.route('/admin/research/edit/<paper_id>', methods=['GET', 'POST'])
@admin_required
def admin_research_edit(paper_id):
    """Edit research paper."""
    paper = next((r for r in research_data if r['id'] == paper_id), None)
    if not paper:
        flash('Research paper not found', 'error')
        return redirect(url_for('admin_research'))
    
    if request.method == 'POST':
        paper['title'] = request.form.get('title')
        paper['authors'] = [a.strip() for a in request.form.get('authors', '').split(',') if a.strip()]
        paper['institution'] = request.form.get('institution')
        paper['year'] = int(request.form.get('year'))
        paper['abstract'] = request.form.get('abstract')
        paper['keywords'] = [k.strip() for k in request.form.get('keywords', '').split(',') if k.strip()]
        paper['research_area'] = request.form.get('research_area')
        paper['pdf_url'] = request.form.get('pdf_url', '#')
        paper['citation'] = request.form.get('citation')
        
        save_json_data('research', research_data)
        flash('Research paper updated successfully!', 'success')
        return redirect(url_for('admin_research'))
    
    return render_template('admin/research_edit.html', paper=paper, action='Edit')


@app.route('/admin/research/delete/<paper_id>', methods=['POST'])
@admin_required
def admin_research_delete(paper_id):
    """Delete research paper."""
    global research_data
    research_data = [r for r in research_data if r['id'] != paper_id]
    save_json_data('research', research_data)
    flash('Research paper deleted successfully!', 'success')
    return redirect(url_for('admin_research'))


# =====================================================
# ADMIN: TESTIMONIALS MANAGEMENT
# =====================================================

@app.route('/admin/testimonials')
@admin_required
def admin_testimonials():
    """List all testimonials."""
    return render_template('admin/testimonials.html', testimonials=testimonials_data)


@app.route('/admin/testimonials/add', methods=['GET', 'POST'])
@admin_required
def admin_testimonial_add():
    """Add new testimonial."""
    if request.method == 'POST':
        max_id = max([t.get('id', 0) for t in testimonials_data], default=0)
        new_testimonial = {
            'id': max_id + 1,
            'name': request.form.get('name'),
            'role': request.form.get('role'),
            'company': request.form.get('company'),
            'avatar': ''.join([n[0] for n in request.form.get('name', 'AB').split()]).upper()[:2],
            'quote': request.form.get('quote'),
            'rating': int(request.form.get('rating', 5))
        }
        
        testimonials_data.append(new_testimonial)
        save_json_data('testimonials', testimonials_data)
        flash('Testimonial added successfully!', 'success')
        return redirect(url_for('admin_testimonials'))
    
    return render_template('admin/testimonial_edit.html', testimonial=None, action='Add')


@app.route('/admin/testimonials/edit/<int:testimonial_id>', methods=['GET', 'POST'])
@admin_required
def admin_testimonial_edit(testimonial_id):
    """Edit testimonial."""
    testimonial = next((t for t in testimonials_data if t.get('id') == testimonial_id), None)
    if not testimonial:
        flash('Testimonial not found', 'error')
        return redirect(url_for('admin_testimonials'))
    
    if request.method == 'POST':
        testimonial['name'] = request.form.get('name')
        testimonial['role'] = request.form.get('role')
        testimonial['company'] = request.form.get('company')
        testimonial['avatar'] = ''.join([n[0] for n in request.form.get('name', 'AB').split()]).upper()[:2]
        testimonial['quote'] = request.form.get('quote')
        testimonial['rating'] = int(request.form.get('rating', 5))
        
        save_json_data('testimonials', testimonials_data)
        flash('Testimonial updated successfully!', 'success')
        return redirect(url_for('admin_testimonials'))
    
    return render_template('admin/testimonial_edit.html', testimonial=testimonial, action='Edit')


@app.route('/admin/testimonials/delete/<int:testimonial_id>', methods=['POST'])
@admin_required
def admin_testimonial_delete(testimonial_id):
    """Delete testimonial."""
    global testimonials_data
    testimonials_data = [t for t in testimonials_data if t.get('id') != testimonial_id]
    save_json_data('testimonials', testimonials_data)
    flash('Testimonial deleted successfully!', 'success')
    return redirect(url_for('admin_testimonials'))


# =====================================================
# ADMIN: TEAM MANAGEMENT
# =====================================================

# Load team data (hardcoded in about page, we'll create a JSON file)
def load_team_data():
    try:
        with open('data/team.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return [
            {'name': 'Dr. Sarah Chen', 'role': 'CEO & Co-Founder', 'bio': 'Former AI Research Lead at Google with 15+ years experience in machine learning and natural language processing.'},
            {'name': 'Michael Rodriguez', 'role': 'CTO & Co-Founder', 'bio': 'Ex-Stanford ML researcher specializing in multi-agent systems and autonomous AI agents.'},
            {'name': 'Dr. Emily Watson', 'role': 'Chief Scientist', 'bio': 'Leading expert in generative AI and neural architecture design with numerous publications.'},
            {'name': 'James Kim', 'role': 'VP of Engineering', 'bio': 'Built AI infrastructure at scale for Fortune 500 companies for over a decade.'},
            {'name': 'Dr. Priya Patel', 'role': 'Head of Research', 'bio': 'Published researcher in explainable AI and AI safety with PhD from MIT.'},
            {'name': 'Alex Thompson', 'role': 'VP of Product', 'bio': 'Product leader with experience launching AI products used by millions.'}
        ]

team_data = load_team_data()

@app.route('/admin/team')
@admin_required
def admin_team():
    """List all team members."""
    return render_template('admin/team.html', team=team_data)


@app.route('/admin/team/add', methods=['GET', 'POST'])
@admin_required
def admin_team_add():
    """Add new team member."""
    global team_data
    if request.method == 'POST':
        new_member = {
            'name': request.form.get('name'),
            'role': request.form.get('role'),
            'bio': request.form.get('bio')
        }
        
        team_data.append(new_member)
        save_json_data('team', team_data)
        flash('Team member added successfully!', 'success')
        return redirect(url_for('admin_team'))
    
    return render_template('admin/team_edit.html', member=None, action='Add')


@app.route('/admin/team/edit/<int:member_index>', methods=['GET', 'POST'])
@admin_required
def admin_team_edit(member_index):
    """Edit team member."""
    global team_data
    if member_index < 0 or member_index >= len(team_data):
        flash('Team member not found', 'error')
        return redirect(url_for('admin_team'))
    
    if request.method == 'POST':
        team_data[member_index]['name'] = request.form.get('name')
        team_data[member_index]['role'] = request.form.get('role')
        team_data[member_index]['bio'] = request.form.get('bio')
        
        save_json_data('team', team_data)
        flash('Team member updated successfully!', 'success')
        return redirect(url_for('admin_team'))
    
    return render_template('admin/team_edit.html', member=team_data[member_index], member_index=member_index, action='Edit')


@app.route('/admin/team/delete/<int:member_index>', methods=['POST'])
@admin_required
def admin_team_delete(member_index):
    """Delete team member."""
    global team_data
    if 0 <= member_index < len(team_data):
        team_data.pop(member_index)
        save_json_data('team', team_data)
        flash('Team member deleted successfully!', 'success')
    return redirect(url_for('admin_team'))


# =====================================================
# ADMIN: CONTACTS MANAGEMENT
# =====================================================

@app.route('/admin/contacts')
@admin_required
def admin_contacts():
    """List all contact submissions."""
    contacts = Contact.query.order_by(Contact.created_at.desc()).all()
    return render_template('admin/contacts.html', contacts=contacts)


@app.route('/admin/contacts/<int:contact_id>/status', methods=['POST'])
@admin_required
def admin_contact_status(contact_id):
    """Update contact status."""
    contact = Contact.query.get_or_404(contact_id)
    contact.status = request.form.get('status', 'new')
    db.session.commit()
    flash('Contact status updated!', 'success')
    return redirect(url_for('admin_contacts'))


@app.route('/admin/contacts/delete/<int:contact_id>', methods=['POST'])
@admin_required
def admin_contact_delete(contact_id):
    """Delete contact."""
    contact = Contact.query.get_or_404(contact_id)
    db.session.delete(contact)
    db.session.commit()
    flash('Contact deleted!', 'success')
    return redirect(url_for('admin_contacts'))


# =====================================================
# ADMIN: NEWSLETTER MANAGEMENT
# =====================================================

@app.route('/admin/newsletter')
@admin_required
def admin_newsletter():
    """List all newsletter subscribers."""
    subscribers = Newsletter.query.order_by(Newsletter.subscribed_at.desc()).all()
    return render_template('admin/newsletter.html', subscribers=subscribers)


@app.route('/admin/newsletter/toggle/<int:subscriber_id>', methods=['POST'])
@admin_required
def admin_newsletter_toggle(subscriber_id):
    """Toggle newsletter subscription status."""
    subscriber = Newsletter.query.get_or_404(subscriber_id)
    subscriber.is_active = not subscriber.is_active
    db.session.commit()
    flash(f"Subscription {'activated' if subscriber.is_active else 'deactivated'}!", 'success')
    return redirect(url_for('admin_newsletter'))


@app.route('/admin/newsletter/delete/<int:subscriber_id>', methods=['POST'])
@admin_required
def admin_newsletter_delete(subscriber_id):
    """Delete newsletter subscriber."""
    subscriber = Newsletter.query.get_or_404(subscriber_id)
    db.session.delete(subscriber)
    db.session.commit()
    flash('Subscriber deleted!', 'success')
    return redirect(url_for('admin_newsletter'))


# =====================================================
# ADMIN: ENROLLMENTS MANAGEMENT
# =====================================================

@app.route('/admin/enrollments')
@admin_required
def admin_enrollments():
    """List all course enrollments."""
    enrollments = CourseEnrollment.query.order_by(CourseEnrollment.enrolled_at.desc()).all()
    return render_template('admin/enrollments.html', enrollments=enrollments, courses=courses_data)


@app.route('/admin/enrollments/<int:enrollment_id>/status', methods=['POST'])
@admin_required
def admin_enrollment_status(enrollment_id):
    """Update enrollment status."""
    enrollment = CourseEnrollment.query.get_or_404(enrollment_id)
    enrollment.status = request.form.get('status', 'pending')
    db.session.commit()
    flash('Enrollment status updated!', 'success')
    return redirect(url_for('admin_enrollments'))


@app.route('/admin/enrollments/delete/<int:enrollment_id>', methods=['POST'])
@admin_required
def admin_enrollment_delete(enrollment_id):
    """Delete enrollment."""
    enrollment = CourseEnrollment.query.get_or_404(enrollment_id)
    db.session.delete(enrollment)
    db.session.commit()
    flash('Enrollment deleted!', 'success')
    return redirect(url_for('admin_enrollments'))


# =====================================================
# ADMIN: RESEARCH SUBMISSIONS MANAGEMENT
# =====================================================

@app.route('/admin/research-submissions')
@admin_required
def admin_research_submissions():
    """List all research submissions."""
    submissions = ResearchSubmission.query.order_by(ResearchSubmission.submitted_at.desc()).all()
    return render_template('admin/research_submissions.html', submissions=submissions)


@app.route('/admin/research-submissions/<int:submission_id>/status', methods=['POST'])
@admin_required
def admin_research_submission_status(submission_id):
    """Update research submission status."""
    submission = ResearchSubmission.query.get_or_404(submission_id)
    submission.status = request.form.get('status', 'submitted')
    db.session.commit()
    flash('Submission status updated!', 'success')
    return redirect(url_for('admin_research_submissions'))


@app.route('/admin/research-submissions/delete/<int:submission_id>', methods=['POST'])
@admin_required
def admin_research_submission_delete(submission_id):
    """Delete research submission."""
    submission = ResearchSubmission.query.get_or_404(submission_id)
    db.session.delete(submission)
    db.session.commit()
    flash('Submission deleted!', 'success')
    return redirect(url_for('admin_research_submissions'))


# =====================================================
# ADMIN: SETTINGS
# =====================================================

@app.route('/admin/settings', methods=['GET', 'POST'])
@admin_required
def admin_settings():
    """Admin settings."""
    admin = Admin.query.get(session['admin_id'])
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'change_password':
            current_password = request.form.get('current_password')
            new_password = request.form.get('new_password')
            confirm_password = request.form.get('confirm_password')
            
            if not admin.check_password(current_password):
                flash('Current password is incorrect', 'error')
            elif new_password != confirm_password:
                flash('New passwords do not match', 'error')
            elif len(new_password) < 6:
                flash('Password must be at least 6 characters', 'error')
            else:
                admin.set_password(new_password)
                db.session.commit()
                flash('Password changed successfully!', 'success')
        
        elif action == 'update_profile':
            admin.email = request.form.get('email')
            db.session.commit()
            flash('Profile updated successfully!', 'success')
        
        elif action == 'update_smtp':
            # Update SMTP settings
            smtp_fields = ['smtp_host', 'smtp_port', 'smtp_username', 'smtp_password', 'sender_email', 'sender_name']
            for field in smtp_fields:
                value = request.form.get(field, '')
                if field == 'smtp_password':
                    if not value:
                        # The field is rendered blank, so empty means keep it.
                        continue
                    value = secret_store.encrypt(value, app.config.get('SECRET_KEY'))
                setting = SiteSettings.query.filter_by(key=field).first()
                if not setting:
                    setting = SiteSettings(key=field, value_type='string')
                    db.session.add(setting)
                setting.set_value(value)
            db.session.commit()
            flash('Email settings saved successfully!', 'success')
        
        elif action == 'test_email':
            test_to = request.form.get('test_email', '')
            if test_to and '@' in test_to:
                from services.email_service import EmailService
                
                success = EmailService.test_email(test_to)
                if success:
                    flash(f'Test email sent to {test_to}!', 'success')
                else:
                    flash('Failed to send test email. Check your SMTP settings.', 'error')
            else:
                flash('Please enter a valid email address.', 'error')
    
    # Get SMTP settings for template
    smtp_settings = {}
    for key in ['smtp_host', 'smtp_port', 'smtp_username', 'smtp_password', 'sender_email', 'sender_name']:
        setting = SiteSettings.query.filter_by(key=key).first()
        if key == 'smtp_password':
            # Report only whether one is stored; the value never leaves the DB.
            smtp_settings[key] = '********' if setting and setting.get_value() else ''
        else:
            smtp_settings[key] = setting.get_value() if setting else ''

    return render_template('admin/settings.html', admin=admin, settings=smtp_settings)



@app.route('/admin/create-user', methods=['GET', 'POST'])
@admin_required
def admin_create_user():
    """Create new admin user."""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        email = request.form.get('email')
        
        if Admin.query.filter_by(username=username).first():
            flash('Username already exists', 'error')
        else:
            new_admin = Admin(username=username, email=email)
            new_admin.set_password(password)
            db.session.add(new_admin)
            db.session.commit()
            flash(f'Admin user "{username}" created successfully!', 'success')
            return redirect(url_for('admin_settings'))
    
    return render_template('admin/create_user.html')


# =====================================================
# ADMIN: MASTERCLASS MANAGEMENT
# =====================================================

def get_masterclass_setting(key, default=None):
    """Get masterclass module setting from database with retry logic."""
    max_retries = 3
    for attempt in range(max_retries):
        try:
            setting = SiteSettings.query.filter_by(key=key).first()
            return setting.get_value() if setting else default
        except Exception as e:
            if attempt < max_retries - 1:
                db.session.rollback()
                import time
                time.sleep(0.5 * (attempt + 1))
                continue
            print(f"Error getting masterclass setting {key}: {e}")
    return default


def set_masterclass_setting(key, value, value_type='bool'):
    """Set masterclass module setting in database with retry logic."""
    max_retries = 3
    for attempt in range(max_retries):
        try:
            setting = SiteSettings.query.filter_by(key=key).first()
            if not setting:
                setting = SiteSettings(key=key, value_type=value_type)
                db.session.add(setting)
            setting.set_value(value)
            db.session.commit()
            return True
        except Exception as e:
            if attempt < max_retries - 1:
                db.session.rollback()
                import time
                time.sleep(0.5 * (attempt + 1))
                continue
            print(f"Error setting masterclass setting {key}: {e}")
    return False


def generate_slug(title):
    """Generate URL-friendly slug from title."""
    slug = re.sub(r'[^\w\s-]', '', title.lower())
    slug = re.sub(r'[\s_-]+', '-', slug)
    slug = slug.strip('-')
    
    # Check for existing slug and make unique if needed
    original_slug = slug
    counter = 1
    while Masterclass.query.filter_by(slug=slug).first():
        slug = f"{original_slug}-{counter}"
        counter += 1
    return slug


def get_active_masterclass():
    """Get active masterclass for website promotion."""
    if not get_masterclass_setting('masterclass_enable_module', True):
        return None
    
    active_statuses = ['published', 'registration_open', 'live']
    masterclass = Masterclass.query.filter(
        Masterclass.status.in_(active_statuses),
        Masterclass.show_floating_button == True
    ).order_by(Masterclass.date.asc()).first()
    
    return masterclass


@app.context_processor
def inject_masterclass():
    """Inject masterclass data into all templates."""
    active_masterclass = get_active_masterclass()
    return {
        'active_masterclass': active_masterclass,
        'mc_module_enabled': get_masterclass_setting('masterclass_enable_module', True),
        'mc_floating_cta_enabled': get_masterclass_setting('masterclass_enable_floating_cta', True),
        'mc_popup_enabled': get_masterclass_setting('masterclass_enable_popup', True),
        'mc_sticky_banner_enabled': get_masterclass_setting('masterclass_enable_sticky_banner', True),
        'mc_homepage_promotion_enabled': get_masterclass_setting('masterclass_enable_homepage_promotion', True),
    }


@app.route('/admin/masterclasses')
@admin_required
def admin_masterclasses():
    """List all masterclasses."""
    status_filter = request.args.get('status', '')
    
    query = Masterclass.query
    
    if status_filter:
        query = query.filter_by(status=status_filter)
    
    masterclasses = query.order_by(Masterclass.date.desc()).all()
    
    # Count by status
    status_counts = {
        'draft': Masterclass.query.filter_by(status='draft').count(),
        'published': Masterclass.query.filter_by(status='published').count(),
        'registration_open': Masterclass.query.filter_by(status='registration_open').count(),
        'live': Masterclass.query.filter_by(status='live').count(),
        'completed': Masterclass.query.filter_by(status='completed').count(),
        'cancelled': Masterclass.query.filter_by(status='cancelled').count(),
    }
    
    return render_template('admin/masterclasses.html', 
                         masterclasses=masterclasses, 
                         status_counts=status_counts,
                         status_filter=status_filter)


@app.route('/admin/masterclasses/create', methods=['GET', 'POST'])
@admin_required
def admin_masterclass_create():
    """Create new masterclass."""
    form = MasterclassForm()
    
    if request.method == 'POST':
        print(f"DEBUG: Form submission received")
        print(f"DEBUG: Title = {form.title.data}")
        print(f"DEBUG: validate_on_submit = {form.validate_on_submit()}")
        
        if not form.validate_on_submit():
            print(f"DEBUG: Form errors = {form.errors}")
            for field, errors in form.errors.items():
                for error in errors:
                    flash(f'{field}: {error}', 'error')
        
        if form.validate_on_submit():
            # Generate slug if not provided
            slug = form.slug.data
            if not slug:
                slug = generate_slug(form.title.data)
            
            # Handle banner image upload vs URL
            banner_image = None
            if 'banner_image_file' in request.files:
                uploaded_file = request.files['banner_image_file']
                if uploaded_file and uploaded_file.filename:
                    banner_image = upload_image(uploaded_file)
            if not banner_image:
                banner_image = form.banner_image.data
            
            masterclass = Masterclass(
                title=form.title.data,
                slug=slug,
                short_description=form.short_description.data,
                detailed_description=form.detailed_description.data,
                banner_image=banner_image,
                thumbnail=form.thumbnail.data,
                featured_image=form.featured_image.data,
                timezone=form.timezone.data,
                duration=int(form.duration.data) if form.duration.data else 60,
                max_seats=int(form.max_seats.data) if form.max_seats.data else 500,
                status=form.status.data,
                is_featured=form.is_featured.data,
                show_floating_button=form.show_floating_button.data,
                show_popup=form.show_popup.data,
                show_sticky_banner=form.show_sticky_banner.data,
                show_homepage_promotion=form.show_homepage_promotion.data,
                meta_title=form.meta_title.data,
                meta_description=form.meta_description.data,
                meta_keywords=form.meta_keywords.data,
                og_image=form.og_image.data,
                canonical_url=form.canonical_url.data,
                about_content=form.about_content.data,
                language=form.language.data,
                mode=form.mode.data,
                instructor_name=form.instructor_name.data,
                instructor_photo=form.instructor_photo.data,
                instructor_designation=form.instructor_designation.data,
                instructor_company=form.instructor_company.data,
                instructor_bio=form.instructor_bio.data,
                instructor_linkedin=form.instructor_linkedin.data,
                instructor_twitter=form.instructor_twitter.data,
                instructor_website=form.instructor_website.data,
            )
            
            # Parse date and time with robust error handling
            date_str = form.date.data
            time_str = form.time.data
            
            if date_str and time_str:
                try:
                    # Handle HTML5 datetime input format if combined
                    if 'T' in date_str:
                        date_parts = date_str.split('T')
                        masterclass.date = datetime.strptime(date_parts[0], '%Y-%m-%d').date()
                    else:
                        masterclass.date = datetime.strptime(date_str, '%Y-%m-%d').date()
                    
                    # Handle time with seconds or without
                    if ':' in time_str:
                        time_parts = time_str.split(':')
                        if len(time_parts) >= 2:
                            hour, minute = int(time_parts[0]), int(time_parts[1])
                            masterclass.time = datetime.strptime(f"{hour}:{minute}", '%H:%M').time()
                except (ValueError, TypeError) as e:
                    print(f"DEBUG: Date/time parsing error: {e}")
                    flash('Invalid date or time format. Please use the date/time pickers.', 'error')
                    return render_template('admin/masterclass_edit.html', form=form, masterclass=None)
            else:
                flash('Date and time are required', 'error')
                return render_template('admin/masterclass_edit.html', form=form, masterclass=None)
            
            # Parse registration opens/closes with robust error handling
            reg_opens = form.registration_opens.data
            reg_closes = form.registration_closes.data
            
            if reg_opens:
                try:
                    # Handle both datetime-local and plain datetime formats
                    if 'T' in str(reg_opens):
                        reg_opens = str(reg_opens).replace('T', ' ')
                    masterclass.registration_opens = datetime.strptime(str(reg_opens).split('.')[0], '%Y-%m-%d %H:%M')
                except (ValueError, TypeError):
                    pass
            
            if reg_closes:
                try:
                    if 'T' in str(reg_closes):
                        reg_closes = str(reg_closes).replace('T', ' ')
                    masterclass.registration_closes = datetime.strptime(str(reg_closes).split('.')[0], '%Y-%m-%d %H:%M')
                except (ValueError, TypeError):
                    pass
            
            try:
                db.session.add(masterclass)
                db.session.commit()
                print(f"DEBUG: Masterclass created with ID {masterclass.id}")
                flash(f'Masterclass "{masterclass.title}" created successfully!', 'success')
                return redirect(url_for('admin_masterclass_edit', masterclass_id=masterclass.id))
            except Exception as e:
                db.session.rollback()
                print(f"DEBUG: Database error = {e}")
                flash(f'Database error: {str(e)}', 'error')
    
    return render_template('admin/masterclass_edit.html', form=form, masterclass=None)


@app.route('/admin/masterclasses/<int:masterclass_id>/edit', methods=['GET', 'POST'])
@admin_required
def admin_masterclass_edit(masterclass_id):
    """Edit existing masterclass."""
    masterclass = Masterclass.query.get_or_404(masterclass_id)
    form = MasterclassForm(obj=masterclass)
    
    if request.method == 'POST':
        if form.validate_on_submit():
            # Update fields
            masterclass.title = form.title.data
            masterclass.slug = form.slug.data if form.slug.data else generate_slug(form.title.data)
            masterclass.short_description = form.short_description.data
            masterclass.detailed_description = form.detailed_description.data
            
            # Handle banner image upload vs URL
            if 'banner_image_file' in request.files:
                uploaded_file = request.files['banner_image_file']
                if uploaded_file and uploaded_file.filename:
                    new_banner = upload_image(uploaded_file)
                    if new_banner:
                        masterclass.banner_image = new_banner
                    # Only update with URL if no new file uploaded
                elif form.banner_image.data:
                    masterclass.banner_image = form.banner_image.data
            else:
                masterclass.banner_image = form.banner_image.data
            
            masterclass.thumbnail = form.thumbnail.data
            masterclass.featured_image = form.featured_image.data
            masterclass.timezone = form.timezone.data
            masterclass.duration = int(form.duration.data) if form.duration.data else 60
            masterclass.max_seats = int(form.max_seats.data) if form.max_seats.data else 500
            masterclass.status = form.status.data
            masterclass.is_featured = form.is_featured.data
            masterclass.show_floating_button = form.show_floating_button.data
            masterclass.show_popup = form.show_popup.data
            masterclass.show_sticky_banner = form.show_sticky_banner.data
            masterclass.show_homepage_promotion = form.show_homepage_promotion.data
            masterclass.meta_title = form.meta_title.data
            masterclass.meta_description = form.meta_description.data
            masterclass.meta_keywords = form.meta_keywords.data
            masterclass.og_image = form.og_image.data
            masterclass.canonical_url = form.canonical_url.data
            masterclass.about_content = form.about_content.data
            masterclass.language = form.language.data
            masterclass.mode = form.mode.data
            masterclass.confirmation_message = request.form.get('confirmation_message', '').strip()
            masterclass.instructor_name = form.instructor_name.data
            masterclass.instructor_photo = form.instructor_photo.data
            masterclass.instructor_designation = form.instructor_designation.data
            masterclass.instructor_company = form.instructor_company.data
            masterclass.instructor_bio = form.instructor_bio.data
            masterclass.instructor_linkedin = form.instructor_linkedin.data
            masterclass.instructor_twitter = form.instructor_twitter.data
            masterclass.instructor_website = form.instructor_website.data
            
            # Parse date and time with robust error handling
            date_str = form.date.data
            time_str = form.time.data
            
            if date_str and time_str:
                try:
                    # Handle HTML5 datetime input format if combined
                    if 'T' in date_str:
                        date_parts = date_str.split('T')
                        masterclass.date = datetime.strptime(date_parts[0], '%Y-%m-%d').date()
                    else:
                        masterclass.date = datetime.strptime(date_str, '%Y-%m-%d').date()
                    
                    # Handle time with seconds or without
                    if ':' in time_str:
                        time_parts = time_str.split(':')
                        if len(time_parts) >= 2:
                            hour, minute = int(time_parts[0]), int(time_parts[1])
                            masterclass.time = datetime.strptime(f"{hour}:{minute}", '%H:%M').time()
                except (ValueError, TypeError) as e:
                    print(f"DEBUG: Date/time parsing error: {e}")
                    flash('Invalid date or time format. Please use the date/time pickers.', 'error')
                    return render_template('admin/masterclass_edit.html', form=form, masterclass=masterclass)
            else:
                flash('Date and time are required', 'error')
                return render_template('admin/masterclass_edit.html', form=form, masterclass=masterclass)
            
            # Parse registration opens/closes with robust error handling
            reg_opens = form.registration_opens.data
            reg_closes = form.registration_closes.data
            
            if reg_opens:
                try:
                    if 'T' in str(reg_opens):
                        reg_opens = str(reg_opens).replace('T', ' ')
                    masterclass.registration_opens = datetime.strptime(str(reg_opens).split('.')[0], '%Y-%m-%d %H:%M')
                except (ValueError, TypeError):
                    pass
            
            if reg_closes:
                try:
                    if 'T' in str(reg_closes):
                        reg_closes = str(reg_closes).replace('T', ' ')
                    masterclass.registration_closes = datetime.strptime(str(reg_closes).split('.')[0], '%Y-%m-%d %H:%M')
                except (ValueError, TypeError):
                    pass
            
            db.session.commit()
            flash(f'Masterclass "{masterclass.title}" updated successfully!', 'success')
    
    # Get JSON fields for display
    what_you_learn = masterclass.get_json_field('what_you_learn')
    who_should_attend = masterclass.get_json_field('who_should_attend')
    prerequisites = masterclass.get_json_field('prerequisites')
    benefits = masterclass.get_json_field('benefits')
    agenda = masterclass.get_json_field('agenda')
    faqs = masterclass.get_json_field('faqs')
    testimonials = masterclass.get_json_field('testimonials')
    reminder_settings = masterclass.get_json_field('reminder_settings')
    
    return render_template('admin/masterclass_edit.html', 
                         form=form, 
                         masterclass=masterclass,
                         what_you_learn=what_you_learn,
                         who_should_attend=who_should_attend,
                         prerequisites=prerequisites,
                         benefits=benefits,
                         agenda=agenda,
                         faqs=faqs,
                         testimonials=testimonials,
                         reminder_settings=reminder_settings)


@app.route('/admin/masterclasses/<int:masterclass_id>/content', methods=['POST'])
@admin_required
def admin_masterclass_content(masterclass_id):
    """Update masterclass rich content sections."""
    masterclass = Masterclass.query.get_or_404(masterclass_id)
    
    # Update JSON fields
    masterclass.set_json_field('what_you_learn', request.json.get('what_you_learn', []))
    masterclass.set_json_field('who_should_attend', request.json.get('who_should_attend', []))
    masterclass.set_json_field('prerequisites', request.json.get('prerequisites', []))
    masterclass.set_json_field('benefits', request.json.get('benefits', []))
    masterclass.set_json_field('agenda', request.json.get('agenda', []))
    masterclass.set_json_field('faqs', request.json.get('faqs', []))
    masterclass.set_json_field('testimonials', request.json.get('testimonials', []))
    masterclass.set_json_field('reminder_settings', request.json.get('reminder_settings', {}))
    
    db.session.commit()
    return jsonify({'success': True, 'message': 'Content updated successfully'})


@app.route('/admin/masterclasses/<int:masterclass_id>/delete', methods=['POST'])
@admin_required
def admin_masterclass_delete(masterclass_id):
    """Delete masterclass."""
    masterclass = Masterclass.query.get_or_404(masterclass_id)
    title = masterclass.title
    db.session.delete(masterclass)
    db.session.commit()
    flash(f'Masterclass "{title}" deleted successfully!', 'success')
    return redirect(url_for('admin_masterclasses'))


@app.route('/admin/masterclasses/<int:masterclass_id>/status', methods=['POST'])
@admin_required
def admin_masterclass_status(masterclass_id):
    """Update masterclass status."""
    masterclass = Masterclass.query.get_or_404(masterclass_id)
    new_status = request.form.get('status')
    if new_status in ['draft', 'published', 'registration_open', 'live', 'completed', 'cancelled']:
        masterclass.status = new_status
        db.session.commit()
        flash(f'Status updated to "{new_status}"', 'success')
    return redirect(url_for('admin_masterclasses'))


@app.route('/admin/masterclasses/<int:masterclass_id>/registrations')
@admin_required
def admin_masterclass_registrations(masterclass_id):
    """View registrations for a masterclass."""
    masterclass = Masterclass.query.get_or_404(masterclass_id)
    registrations = masterclass.registrations.order_by(MasterclassRegistration.created_at.desc()).all()
    
    return render_template('admin/masterclass_registrations.html',
                         masterclass=masterclass,
                         registrations=registrations)


@app.route('/admin/masterclasses/<int:masterclass_id>/bulk-email', methods=['POST'])
@admin_required
def admin_masterclass_bulk_email(masterclass_id):
    """Send bulk email to all registrants."""

    masterclass = Masterclass.query.get_or_404(masterclass_id)

    subject = request.form.get('subject', '').strip()
    message = request.form.get('message', '').strip()
    include_masterclass_info = request.form.get('include_masterclass_info') == 'on'

    if not subject or not message:
        flash('Subject and message are required.', 'error')
        return redirect(url_for('admin_masterclass_registrations', masterclass_id=masterclass_id))

    registrations = masterclass.registrations.filter_by(status='confirmed').all()

    if not registrations:
        flash('No confirmed registrations found.', 'warning')
        return redirect(url_for('admin_masterclass_registrations', masterclass_id=masterclass_id))

    event_datetime = datetime.combine(masterclass.date, masterclass.time)
    event_date_str = event_datetime.strftime('%B %d, %Y')
    event_time_str = masterclass.time.strftime('%I:%M %p')

    # Convert new lines to HTML before using in f-string
    message_html = message.replace("\n", "<br>")

    sent_count = 0
    failed_count = 0

    for reg in registrations:
        try:

            # Optional location
            location_html = ""
            location_text = ""

            if getattr(masterclass, "location", None):
                location_html = f"""
                <p style="margin:5px 0;">
                    <strong>Location:</strong> {masterclass.location}
                </p>
                """
                location_text = f"Location: {masterclass.location}"

            # Optional event footer
            footer_html = ""

            if include_masterclass_info:
                footer_html = f"""
                <div style="margin-top:30px;padding-top:20px;border-top:1px solid #e5e7eb;">
                    <h4 style="color:#4f46e5;margin-bottom:10px;">
                        {masterclass.title}
                    </h4>

                    <p style="margin:5px 0;">
                        <strong>Date:</strong> {event_date_str}
                    </p>

                    <p style="margin:5px 0;">
                        <strong>Time:</strong> {event_time_str}
                    </p>

                    {location_html}
                </div>
                """

            html_content = f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">

<style>
body {{
    font-family: Arial, sans-serif;
    line-height: 1.6;
    color: #333;
    max-width: 600px;
    margin: 0 auto;
    padding: 20px;
}}

.header {{
    background: linear-gradient(135deg,#4f46e5,#8b5cf6);
    color: white;
    padding: 30px;
    text-align: center;
    border-radius: 8px 8px 0 0;
}}

.content {{
    background: #fff;
    padding: 30px;
    border: 1px solid #e5e7eb;
    border-top: none;
}}

.footer {{
    background: #f9fafb;
    padding: 20px;
    text-align: center;
    font-size: 12px;
    color: #6b7280;
    border-radius: 0 0 8px 8px;
}}
</style>

</head>

<body>

<div class="header">
<h2>{masterclass.title}</h2>
</div>

<div class="content">

<p>Dear {reg.first_name},</p>

<p>{message_html}</p>

{footer_html}

</div>

<div class="footer">

<p>
You're receiving this email because you registered for
<strong>{masterclass.title}</strong>.
</p>

<p>
Registration ID:
<strong>{reg.registration_id}</strong>
</p>

</div>

</body>
</html>
"""

            text_content = f"""
{masterclass.title}

Dear {reg.first_name},

{message}

----------------------------------------

Date: {event_date_str}

Time: {event_time_str}

{location_text}

Registration ID: {reg.registration_id}

You're receiving this email because you registered for this masterclass.
"""

            result = EmailService.send_email(
                reg.email,
                subject,
                html_content,
                text_content
            )

            if result:
                sent_count += 1
            else:
                failed_count += 1

        except Exception as e:
            print(f"Failed to send email to {reg.email}: {e}")
            failed_count += 1

    flash(
        f'Bulk email completed. Sent: {sent_count}, Failed: {failed_count}',
        'success' if failed_count == 0 else 'warning'
    )

    return redirect(
        url_for(
            'admin_masterclass_registrations',
            masterclass_id=masterclass_id
        )
    )


@app.route('/admin/masterclasses/<int:masterclass_id>/analytics')
@admin_required
def admin_masterclass_analytics(masterclass_id):
    """View analytics for a masterclass."""
    masterclass = Masterclass.query.get_or_404(masterclass_id)
    
    # Get analytics data
    page_views = MasterclassAnalytics.query.filter_by(
        masterclass_id=masterclass_id, 
        event_type='page_view'
    ).count()
    
    total_registrations = masterclass.registrations.count()
    confirmed_registrations = masterclass.registrations.filter_by(status='confirmed').count()
    
    # Daily registrations for the last 30 days
    thirty_days_ago = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    daily_stats = db.session.query(
        func.date(MasterclassRegistration.created_at).label('date'),
        func.count(MasterclassRegistration.id).label('count')
    ).filter(
        MasterclassRegistration.masterclass_id == masterclass_id,
        MasterclassRegistration.created_at >= thirty_days_ago
    ).group_by(func.date(MasterclassRegistration.created_at)).all()
    
    # Country distribution
    country_stats = db.session.query(
        MasterclassRegistration.country,
        func.count(MasterclassRegistration.id).label('count')
    ).filter(
        MasterclassRegistration.masterclass_id == masterclass_id
    ).group_by(MasterclassRegistration.country).all()
    
    # Device distribution
    device_stats = db.session.query(
        MasterclassRegistration.device,
        func.count(MasterclassRegistration.id).label('count')
    ).filter(
        MasterclassRegistration.masterclass_id == masterclass_id
    ).group_by(MasterclassRegistration.device).all()
    
    # Recent activity
    recent_analytics = MasterclassAnalytics.query.filter_by(
        masterclass_id=masterclass_id
    ).order_by(MasterclassAnalytics.created_at.desc()).limit(50).all()
    
    return render_template('admin/masterclass_analytics.html',
                         masterclass=masterclass,
                         page_views=page_views,
                         total_registrations=total_registrations,
                         confirmed_registrations=confirmed_registrations,
                         daily_stats=daily_stats,
                         country_stats=country_stats,
                         device_stats=device_stats,
                         recent_analytics=recent_analytics)


# =====================================================
# PUBLIC MASTERCLASS ROUTES
# =====================================================

@app.route('/masterclass/<slug>')
def masterclass_detail(slug):
    """Public masterclass detail page."""
    masterclass = Masterclass.query.filter_by(slug=slug).first_or_404()
    
    # Increment view count
    if masterclass.view_count is None:
        masterclass.view_count = 1
    else:
        masterclass.view_count += 1
    db.session.commit()
    
    # Track analytics
    try:
        analytics = MasterclassAnalytics(
            masterclass_id=masterclass.id,
            event_type='page_view',
            ip_address=request.remote_addr,
            user_agent=request.user_agent.string,
            device='mobile' if 'mobile' in request.user_agent.string.lower() else 'desktop',
            utm_source=request.args.get('utm_source'),
            utm_medium=request.args.get('utm_medium'),
            utm_campaign=request.args.get('utm_campaign')
        )
        db.session.add(analytics)
        db.session.commit()
    except Exception:
        pass
    
    # Check if registration is open
    now = datetime.utcnow()
    registration_open = True
    
    if masterclass.registration_closes:
        closes_time = masterclass.registration_closes.replace(tzinfo=None) if masterclass.registration_closes.tzinfo else masterclass.registration_closes
        registration_open = now < closes_time
    
    if masterclass.registration_opens:
        opens_time = masterclass.registration_opens.replace(tzinfo=None) if masterclass.registration_opens.tzinfo else masterclass.registration_opens
        registration_open = registration_open and now >= opens_time
    
    seats_available = masterclass.available_seats > 0
    
    # Get JSON fields
    what_you_learn = masterclass.get_json_field('what_you_learn')
    who_should_attend = masterclass.get_json_field('who_should_attend')
    prerequisites = masterclass.get_json_field('prerequisites')
    benefits = masterclass.get_json_field('benefits')
    agenda = masterclass.get_json_field('agenda')
    faqs = masterclass.get_json_field('faqs')
    testimonials = masterclass.get_json_field('testimonials')
    
    form = MasterclassRegistrationForm()
    
    return render_template('masterclass_detail.html',
                         masterclass=masterclass,
                         form=form,
                         registration_open=registration_open,
                         seats_available=seats_available,
                         what_you_learn=what_you_learn,
                         who_should_attend=who_should_attend,
                         prerequisites=prerequisites,
                         benefits=benefits,
                         agenda=agenda,
                         faqs=faqs,
                         testimonials=testimonials)


@app.route('/masterclass/<slug>/register', methods=['POST'])
def masterclass_register(slug):
    """Handle masterclass registration."""
    masterclass = Masterclass.query.filter_by(slug=slug).first_or_404()
    
    # Get JSON data (same way other forms work)
    if request.is_json:
        data = request.get_json()
    else:
        data = {k: v for k, v in request.form.items()}
    
    # Check if registration is open
    now = datetime.utcnow()
    registration_open = True
    
    if masterclass.registration_closes:
        closes_time = masterclass.registration_closes.replace(tzinfo=None) if masterclass.registration_closes.tzinfo else masterclass.registration_closes
        registration_open = now < closes_time
    
    if masterclass.registration_opens:
        opens_time = masterclass.registration_opens.replace(tzinfo=None) if masterclass.registration_opens.tzinfo else masterclass.registration_opens
        registration_open = registration_open and now >= opens_time
    
    if not registration_open:
        return jsonify({'success': False, 'message': 'Registration is closed'}), 400
    
    # Check seat availability
    if masterclass.available_seats <= 0:
        return jsonify({'success': False, 'message': 'All seats are taken'}), 400
    
    # Validate required fields
    email = data.get('email', '').lower().strip()
    first_name = data.get('first_name', '').strip()
    last_name = data.get('last_name', '').strip()
    
    if not first_name:
        return jsonify({'success': False, 'message': 'First name is required'}), 400
    if not last_name:
        return jsonify({'success': False, 'message': 'Last name is required'}), 400
    if not email:
        return jsonify({'success': False, 'message': 'Email is required'}), 400
    
    # Validate email format
    import re
    if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email):
        return jsonify({'success': False, 'message': 'Please enter a valid email address'}), 400
    
    # Check for duplicate registration
    existing = MasterclassRegistration.query.filter_by(
        masterclass_id=masterclass.id,
        email=email
    ).first()
    
    if existing:
        return jsonify({'success': False, 'message': 'You have already registered for this masterclass'}), 400
    
    # Generate unique registration ID
    registration_id = f"MC-{masterclass.id}-{uuid.uuid4().hex[:6].upper()}"
    
    # Create registration
    registration = MasterclassRegistration(
        masterclass_id=masterclass.id,
        first_name=first_name,
        last_name=last_name,
        email=email,
        phone=data.get('phone', '').strip() if data.get('phone') else None,
        country=data.get('country', '').strip() if data.get('country') else None,
        company=data.get('company', '').strip() if data.get('company') else None,
        job_title=data.get('job_title', '').strip() if data.get('job_title') else None,
        experience=data.get('experience', '').strip() if data.get('experience') else None,
        industry=data.get('industry', '').strip() if data.get('industry') else None,
        linkedin=data.get('linkedin', '').strip() if data.get('linkedin') else None,
        receive_updates=bool(data.get('receive_updates')),
        registration_id=registration_id,
        status='confirmed',
        source_page=request.referrer,
        ip_address=request.remote_addr,
        user_agent=request.user_agent.string,
        device='mobile' if 'mobile' in request.user_agent.string.lower() else 'desktop',
        utm_source=request.args.get('utm_source'),
        utm_medium=request.args.get('utm_medium'),
        utm_campaign=request.args.get('utm_campaign')
    )
    
    db.session.add(registration)
    
    # Also create a Lead entry (same as other forms)
    try:
        lead = Lead(
            name=f"{first_name} {last_name}",
            email=email,
            phone=data.get('phone', '').strip() if data.get('phone') else None,
            company=data.get('company', '').strip() if data.get('company') else None,
            form_type='masterclass',
            status='new',
            ip_address=request.remote_addr
        )
        db.session.add(lead)
    except Exception as e:
        print(f"Failed to create lead: {e}")
    
    # Track analytics
    try:
        analytics = MasterclassAnalytics(
            masterclass_id=masterclass.id,
            event_type='registration',
            event_data=json.dumps({'registration_id': registration_id}),
            ip_address=request.remote_addr,
            device='mobile' if 'mobile' in request.user_agent.string.lower() else 'desktop'
        )
        db.session.add(analytics)
    except Exception:
        pass
    
    db.session.commit()
    
    # Send confirmation email to participant
    try:
        EmailService.send_masterclass_confirmation(registration, masterclass)
    except Exception as e:
        print(f"Failed to send confirmation email: {e}")
    
    # Send admin notification
    try:
        admin_email = EmailService.get_setting('masterclass_admin_email', 'admin@humisense.com')
        subject = f"New Masterclass Registration - {masterclass.title}"
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #4f46e5; color: white; padding: 20px; border-radius: 8px 8px 0 0; }}
                .content {{ background: #f9fafb; padding: 20px; border-radius: 0 0 8px 8px; }}
                .field {{ margin-bottom: 15px; }}
                .label {{ font-weight: bold; color: #4f46e5; }}
                .value {{ margin-top: 5px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2>New Masterclass Registration</h2>
                </div>
                <div class="content">
                    <p><strong>Masterclass:</strong> {masterclass.title}</p>
                    <div class="field">
                        <div class="label">Name:</div>
                        <div class="value">{first_name} {last_name}</div>
                    </div>
                    <div class="field">
                        <div class="label">Email:</div>
                        <div class="value"><a href="mailto:{email}">{email}</a></div>
                    </div>
                    <div class="field">
                        <div class="label">Phone:</div>
                        <div class="value">{data.get('phone', 'N/A')}</div>
                    </div>
                    <div class="field">
                        <div class="label">Company:</div>
                        <div class="value">{data.get('company', 'N/A')}</div>
                    </div>
                    <div class="field">
                        <div class="label">Job Title:</div>
                        <div class="value">{data.get('job_title', 'N/A')}</div>
                    </div>
                    <div class="field">
                        <div class="label">Registration ID:</div>
                        <div class="value">{registration_id}</div>
                    </div>
                </div>
            </div>
        </body>
        </html>
        """
        
        EmailService.send_email(admin_email, subject, html_content)
    except Exception as e:
        print(f"Failed to send admin notification: {e}")
    
    return jsonify({
        'success': True, 
        'message': 'Registration successful!',
        'registration_id': registration_id
    })


@app.route('/api/masterclass/<slug>/seats')
def api_masterclass_seats(slug):
    """Get real-time seat availability."""
    masterclass = Masterclass.query.filter_by(slug=slug).first_or_404()
    
    return jsonify({
        'available_seats': masterclass.available_seats,
        'max_seats': masterclass.max_seats,
        'registered_count': masterclass.registered_count,
        'seats_percentage': masterclass.seats_percentage
    })


@app.route('/api/masterclass/countdown/<slug>')
def api_masterclass_countdown(slug):
    """Get countdown data for masterclass."""
    masterclass = Masterclass.query.filter_by(slug=slug).first_or_404()
    
    # Calculate target datetime
    target_dt = datetime.combine(masterclass.date, masterclass.time)
    
    return jsonify({
        'target_timestamp': int(target_dt.timestamp()),
        'title': masterclass.title,
        'status': masterclass.status
    })


@app.route('/api/masterclass/active')
def api_masterclass_active():
    """Get active masterclass for website promotion."""
    active_masterclass = get_active_masterclass()
    
    if not active_masterclass:
        return jsonify({'active': False})
    
    return jsonify({
        'active': True,
        'id': active_masterclass.id,
        'title': active_masterclass.title,
        'slug': active_masterclass.slug,
        'short_description': active_masterclass.short_description,
        'date': active_masterclass.date.isoformat(),
        'time': active_masterclass.time.isoformat(),
        'available_seats': active_masterclass.available_seats,
        'show_floating_button': active_masterclass.show_floating_button,
        'show_popup': active_masterclass.show_popup,
        'show_sticky_banner': active_masterclass.show_sticky_banner,
        'show_homepage_promotion': active_masterclass.show_homepage_promotion
    })


# =====================================================
# MASTERCLASS SETTINGS
# =====================================================

@app.route('/admin/masterclass-settings', methods=['GET', 'POST'])
@admin_required
def admin_masterclass_settings():
    """Masterclass module settings."""
    form = MasterclassSettingsForm()
    
    if request.method == 'POST':
        settings_mapping = [
            ('masterclass_enable_module', form.enable_module.data),
            ('masterclass_enable_homepage_promotion', form.enable_homepage_promotion.data),
            ('masterclass_enable_floating_cta', form.enable_floating_cta.data),
            ('masterclass_enable_popup', form.enable_popup.data),
            ('masterclass_enable_sticky_banner', form.enable_sticky_banner.data),
            ('masterclass_enable_reminder_emails', form.enable_reminder_emails.data),
            ('masterclass_enable_calendar_integration', form.enable_calendar_integration.data),
            ('masterclass_enable_waitlist', form.enable_waitlist.data),
            ('masterclass_enable_certificates', form.enable_certificates.data),
            ('masterclass_enable_analytics', form.enable_analytics.data),
        ]
        
        for key, value in settings_mapping:
            set_masterclass_setting(key, value)
        
        if form.admin_email.data:
            set_masterclass_setting('masterclass_admin_email', form.admin_email.data, 'string')
        
        flash('Settings saved successfully!', 'success')
        return redirect(url_for('admin_masterclass_settings'))
    
    # Load current settings
    form.enable_module.data = get_masterclass_setting('masterclass_enable_module', True)
    form.enable_homepage_promotion.data = get_masterclass_setting('masterclass_enable_homepage_promotion', True)
    form.enable_floating_cta.data = get_masterclass_setting('masterclass_enable_floating_cta', True)
    form.enable_popup.data = get_masterclass_setting('masterclass_enable_popup', False)
    form.enable_sticky_banner.data = get_masterclass_setting('masterclass_enable_sticky_banner', False)
    form.enable_reminder_emails.data = get_masterclass_setting('masterclass_enable_reminder_emails', True)
    form.enable_calendar_integration.data = get_masterclass_setting('masterclass_enable_calendar_integration', True)
    form.enable_waitlist.data = get_masterclass_setting('masterclass_enable_waitlist', False)
    form.enable_certificates.data = get_masterclass_setting('masterclass_enable_certificates', False)
    form.enable_analytics.data = get_masterclass_setting('masterclass_enable_analytics', True)
    form.admin_email.data = get_masterclass_setting('masterclass_admin_email', '')
    
    return render_template('admin/masterclass_settings.html', form=form)


if __name__ == '__main__':
    # init_admin_user() already ran at import; debug comes from the config so
    # the dev server is never a way to expose the Werkzeug debugger in prod.
    app.run(
        host=os.environ.get('DEV_HOST', '127.0.0.1'),
        port=int(os.environ.get('DEV_PORT', 5000)),
        debug=app.config.get('DEBUG', False),
    )