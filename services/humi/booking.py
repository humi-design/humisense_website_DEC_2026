"""Quick booking from inside the chat.

A visitor can give their email, phone and problem in one message, or fill the
booking card. Either way the enquiry is stored as a lead (so the team sees it
in one place) and a booking (so the preferred time is not lost), then mailed
out in the same structured shape as any other Humi enquiry.
"""

import logging
import re

from extensions import db
from models import HumiBooking
from services.email_service import EmailService
from services.form_service import FormService

from . import conversation as conversation_service
from .leads import NOTIFY_TO

logger = logging.getLogger(__name__)

# Deliberately narrow: a false positive here silently swallows a real message
# and books a meeting nobody asked for. A bare run of digits is not accepted —
# "1234567 units" is an order quantity, not a phone number — so a candidate
# must either be international (+) or contain a grouping separator.
EMAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
PHONE_RE = re.compile(r'(?<![\w@.])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{1,4}\)[\s.-]?)?\d[\d\s().-]{5,20}\d')

# Words that mean the visitor wants a call or meeting rather than a document.
BOOKING_INTENT = (
    'book', 'appointment', 'schedule', 'call me', 'call back', 'meeting',
    'demo', 'consultation', 'talk to', 'speak to', 'speak with', 'talk with',
    'arrange', 'set up a call', 'set up time', 'available', 'reach me',
)

TIME_HINTS = (
    'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
    'tomorrow', 'today', 'morning', 'afternoon', 'evening', 'next week',
    'this week', 'asap', 'anytime', 'am', 'pm', 'ist', 'utc', 'est', 'pst', 'gmt',
    'cet', 'aest', 'gst', 'sgt', 'cst',
)


def find_email(text):
    """Return the first plausible email address in free text, lowercased."""
    match = EMAIL_RE.search(text or '')
    return match.group(0).lower() if match else None


def find_phone(text):
    """Return the first plausible phone number, or None.

    Requires either an international prefix or internal grouping, so a bare
    run of digits such as an order quantity is never mistaken for a number.
    """
    for match in PHONE_RE.finditer(text or ''):
        candidate = match.group(0).strip().rstrip('.-')
        digits = re.sub(r'\D', '', candidate)
        if not 7 <= len(digits) <= 15:
            continue
        if candidate.startswith('+') or re.search(r'[\s().-]', candidate[1:]):
            return candidate
    return None


def wants_booking(text):
    """True when the message asks for a call, meeting or demo."""
    lowered = (text or '').lower()
    return any(phrase in lowered for phrase in BOOKING_INTENT)


def find_preferred_time(text):
    """Return the visitor's own words about timing, if they gave any.

    Pulls the clause that mentions a time rather than the whole message: the
    full text is already stored as the issue, and repeating it as a time
    preference makes the notification harder to scan.
    """
    lowered = (text or '').lower()
    if not any(hint in lowered for hint in TIME_HINTS):
        return None
    for clause in re.split(r'[.,;!?\n]', text or ''):
        if any(hint in clause.lower() for hint in TIME_HINTS):
            cleaned = ' '.join(clause.split())
            if cleaned:
                return cleaned[:120]
    return None


def _existing(conversation, email):
    return (HumiBooking.query
            .filter_by(conversation_id=conversation.id, email=email)
            .order_by(HumiBooking.id.desc())
            .first())


def create(conversation, data):
    """Validate and store a booking, plus the lead it belongs to.

    Returns (booking, error, created). `error` is a sentence safe to show the
    visitor. A repeat submission for the same email in the same conversation
    returns the stored booking with created=False, so the notification is not
    sent twice.
    """
    email = (data.get('email') or '').strip().lower()
    name = (data.get('name') or '').strip()
    phone = (data.get('phone') or '').strip()

    if not email:
        return None, 'Please add an email address so we can confirm the time.', False
    if not FormService.validate_email(email):
        return None, 'That email address does not look right. Could you check it?', False
    if phone and not FormService.validate_phone(phone):
        return None, 'That phone number does not look right. Could you check it?', False

    existing = _existing(conversation, email)
    if existing:
        return existing, None, False

    issue = (data.get('issue') or '').strip()[:2000] or None
    company = (data.get('company') or '').strip()[:100] or None
    preferred = (data.get('preferred_time') or '').strip()[:120] or None
    timezone_name = (data.get('timezone') or '').strip()[:64] or None

    # The lead is the single record the team works from; the booking only adds
    # the time. Reusing the lead path means existing admin and notifications
    # keep working without a second inbox.
    lead, error, _ = conversation_service.capture_lead(conversation, {
        'name': name or email.split('@')[0],
        'email': email,
        'company': company,
        'phone': phone,
        'requirements': issue,
        'consent': True,
    })
    if error:
        return None, error, False
    if lead is None:
        return None, 'We could not save that just now. Please try again.', False

    booking = HumiBooking(
        conversation_id=conversation.id,
        lead_id=lead.id if lead else None,
        name=(name or email.split('@')[0])[:100],
        email=email[:120],
        phone=phone[:20] or None,
        company=company,
        issue=issue,
        preferred_time=preferred,
        timezone=timezone_name,
        status='new',
    )
    db.session.add(booking)
    db.session.commit()

    notify(booking, conversation)
    return booking, None, True


def build_notification(booking, conversation=None):
    """Compose the internal booking email. Scannable, no HTML tricks."""
    import html

    def esc(value):
        return html.escape(value or '')

    rows = [
        ('Name', booking.name),
        ('Email', booking.email),
        ('Phone', booking.phone),
        ('Company', booking.company),
        ('Preferred time', booking.preferred_time),
        ('Timezone', booking.timezone),
        ('What they want to solve', booking.issue),
    ]
    if conversation is not None:
        rows.append(('Conversation', '#' + str(conversation.id)))

    body_rows = ''.join(
        '<tr><td style="padding:4px 12px 4px 0;color:#5c6572;vertical-align:top">%s</td>'
        '<td style="padding:4px 0">%s</td></tr>' % (esc(label), esc(value))
        for label, value in rows if value
    )

    html_body = (
        '<div style="font-family:system-ui,-apple-system,Segoe UI,sans-serif;'
        'font-size:14px;color:#0d1117">'
        '<p style="margin:0 0 4px;font-size:12px;letter-spacing:.08em;'
        'text-transform:uppercase;color:#8a6410">Humi booking</p>'
        '<h2 style="margin:0 0 14px;font-size:18px">Consultation requested in chat</h2>'
        '<table style="border-collapse:collapse">%s</table>'
        '<p style="margin:18px 0 0;font-size:12px;color:#5c6572">'
        'The visitor asked for a call. Reply to this email to reach them directly.</p>'
        '</div>' % body_rows
    )

    text_lines = ['Humi booking', '']
    for label, value in rows:
        if value:
            text_lines.append('%s: %s' % (label, value))

    subject = 'Humi booking: %s%s' % (
        _subject_safe(booking.name) or booking.email,
        (' (%s)' % _subject_safe(booking.company)) if booking.company else '',
    )
    return subject, html_body, '\n'.join(text_lines)


def _subject_safe(value):
    """Flatten a header value: no tags, no newlines, no header injection."""
    flat = re.sub(r'<[^>]*>', '', value or '')
    flat = re.sub(r'[\r\n\t]+', ' ', flat)
    return ' '.join(flat.split())[:80]


def notify(booking, conversation=None):
    """Send the booking notification. Never raises: the booking is already saved."""
    subject, html_body, text_body = build_notification(booking, conversation)
    try:
        sent = EmailService.send_email(
            NOTIFY_TO, subject, html_body, text_body, email_type='humi-booking')
    except Exception as exc:
        logger.warning('Humi booking notification failed: %s', exc)
        booking.email_sent = False
        booking.email_error = str(exc)[:300]
        db.session.commit()
        return False

    booking.email_sent = bool(sent)
    booking.email_error = None if sent else 'SMTP not configured or delivery failed'
    db.session.commit()
    return bool(sent)


def already_booked(conversation):
    """True when this conversation already has a booking, so we stop asking."""
    if conversation is None or conversation.id is None:
        return False
    return (HumiBooking.query
            .filter_by(conversation_id=conversation.id)
            .first() is not None)


def capture_from_text(conversation, text, state=None):
    """Store a booking when a chat message carries contact details.

    Returns the booking when one was created or already existed, otherwise
    None. Silence is intentional: a message that happens to contain an email
    but is really a question should still be answered normally, so the caller
    keeps the model's reply and only adds a confirmation when this returns.
    """
    email = find_email(text)
    if not email:
        return None

    phone = find_phone(text)
    state = state or {}
    booking, error, _ = create(conversation, {
        'name': state.get('contact_name') or '',
        'email': email,
        'phone': phone or '',
        'company': state.get('company') or '',
        'issue': state.get('challenge_text') or text,
        'preferred_time': find_preferred_time(text) or '',
        'timezone': state.get('timezone') or '',
    })
    if error:
        logger.info('Humi booking from text rejected: %s', error)
        return None
    return booking
