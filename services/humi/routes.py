"""HTTP surface for Humi.

Kept in a blueprint so the 3000-line app.py does not grow another section.
Every route is POST, same-origin, size-capped and rate-limited per session.
"""

import logging
import time

from flask import Blueprint, current_app, jsonify, request, session

from extensions import db
from models import HumiConversation, HumiProjectBrief
from services.humi import booking as booking_service
from services.humi import conversation
from services.humi.leads import notify as notify_lead
from services.humi.llm import llm
from services.form_service import FormService
from services.client_ip import client_ip

logger = logging.getLogger(__name__)

bp = Blueprint('humi', __name__, url_prefix='/api/humi')

# Per-session send budgets. Deliberately modest: a real consultation is short,
# and this is the cheapest possible guard against a scripted client. Leads get
# a tighter budget than messages because a visitor submits at most once or
# twice, and each accepted lead sends an email.
RATE_WINDOW_SECONDS = 60
RATE_MAX_MESSAGES = 12
RATE_MAX_LEADS = 3
RATE_MAX_BRIEFS = 4
RATE_MAX_BOOKINGS = 3

MAX_MESSAGE_CHARS = 1500


def _client_key():
    """Identify the caller for rate limiting.

    The session id is the primary key because it is what the conversation is
    bound to; the IP is only a fallback for a client that sends no session.
    """
    # Keyed on the signed Flask session plus the address. The client-supplied
    # session_id is deliberately ignored: it is attacker-controlled, so a script
    # could rotate it per request and never hit a limit.
    sid = session.get(_SESSION_KEY)
    ip = client_ip()
    if sid:
        return 's:' + str(sid)[:64] + '|' + ip
    return 'i:' + ip


def _rate_limit_store():
    store = current_app.extensions.get('humi_rate')
    if store is None:
        store = {}
        current_app.extensions['humi_rate'] = store
    return store


def _check_rate(key, limit=RATE_MAX_MESSAGES, scope='msg'):
    """Sliding-ish window kept in process memory.

    The shared host runs a single Passenger process, so memory is adequate and
    avoids Redis, which the deployment target does not offer.
    """
    key = scope + '|' + key
    now = time.time()
    store = _rate_limit_store()
    if len(store) > 5000:
        # Bound memory: drop expired buckets when the table grows.
        for k in [k for k, v in store.items() if now - v[0] > RATE_WINDOW_SECONDS * 4]:
            store.pop(k, None)
    window_start, count = store.get(key, (now, 0))
    if now - window_start > RATE_WINDOW_SECONDS:
        window_start, count = now, 0
    count += 1
    store[key] = (window_start, count)
    return count <= limit


def _payload():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


# --- Conversation ownership -------------------------------------------------
# A conversation id is a bearer token: whoever sends it gets the transcript.
# The id alone must therefore not be enough, because ids travel in JSON bodies,
# browser history and shared links. The visitor's signed Flask session records
# which conversation it created, and only that session can read it back.

_SESSION_KEY = 'humi_session_id'


def _claimed_session_id():
    """The conversation this browser session owns, if any."""
    return session.get(_SESSION_KEY)


def _claim(conversation):
    """Bind a conversation to this browser session."""
    session[_SESSION_KEY] = conversation.session_id
    session.modified = True
    return conversation


def _owned_conversation(session_id):
    """Return the conversation only when this browser session owns it."""
    claimed = _claimed_session_id()
    if not claimed or not session_id or session_id != claimed:
        return None
    return HumiConversation.query.filter_by(session_id=claimed).first()


def _conversation_for(data):
    """Resolve the caller's conversation, creating one on first contact.

    A session that presents an id it does not own is given a fresh
    conversation rather than an error: the visitor may simply have an old id
    in local storage from before the session cookie existed.
    """
    owned = _owned_conversation(data.get('session_id'))
    if owned is not None:
        return owned
    if _claimed_session_id():
        existing = HumiConversation.query.filter_by(
            session_id=_claimed_session_id()).first()
        if existing is not None:
            return existing
    return _claim(conversation.get_or_create(None))


@bp.post('/message')
def humi_message():
    """One conversational turn. Exactly one model call on the happy path."""
    if not _check_rate(_client_key()):
        return jsonify({
            'success': False,
            'message': 'That is a lot of messages at once. Please wait a moment '
                       'and continue, or email info@humisense.com.',
        }), 429

    data = _payload()
    text = (data.get('message') or '').strip()
    if not text:
        return jsonify({'success': False, 'message': 'Please type a message.'}), 400
    if len(text) > MAX_MESSAGE_CHARS:
        return jsonify({
            'success': False,
            'message': 'That message is a little long. Could you shorten it?',
        }), 413

    conv = _conversation_for(data)

    # Capture contact details before the model call: if the provider is rate
    # limited or down, the visitor's email must still reach the team.
    booking = None
    try:
        booking = booking_service.capture_from_text(conv, text)
    except Exception:
        logger.exception('Humi booking capture from text failed')

    try:
        reply, card, offered = conversation.handle_message(conv, text)
    except conversation.HumiUnavailable:
        if booking is not None:
            return jsonify({
                'success': True,
                'session_id': conv.session_id,
                'reply': 'I have your details and passed them to the Humisense '
                         'team, who will email you to confirm a time. My AI '
                         'connection is limited right now, so a person will '
                         'follow up rather than me.',
                'recommendation': None,
                'offered_lead': False,
                'booking': True,
            })
        return jsonify({
            'success': False,
            'unavailable': True,
            'session_id': conv.session_id,
            'message': 'Humi cannot reach its AI service right now. '
                       'You can still send your enquiry to the Humisense team.',
        }), 503
    except conversation.RateLimited:
        return jsonify({
            'success': False,
            'session_id': conv.session_id,
            'message': 'Please wait a moment before the next message.',
        }), 429
    except Exception:
        logger.exception('Humi turn failed')
        return jsonify({
            'success': False,
            'session_id': conv.session_id,
            'message': 'Something went wrong on our side. Please try again.',
        }), 500

    return jsonify({
        'success': True,
        'session_id': conv.session_id,
        'reply': reply,
        'recommendation': card,
        'offered_lead': offered,
        'booking': bool(booking),
        # Offer the card once the visitor has shown a problem or asked for a
        # call, and only if we do not already have their details.
        'offer_booking': bool(
            booking is None
            and not booking_service.already_booked(conv)
            and (offered or booking_service.wants_booking(text))
        ),
    })


@bp.post('/history')
def humi_history():
    """Replay a stored conversation. No model call."""
    data = _payload()
    sid = data.get('session_id')
    if not sid:
        return jsonify({'success': True, 'messages': []})
    conv = _owned_conversation(sid)
    if not conv:
        return jsonify({'success': True, 'messages': []})
    return jsonify({'success': True, 'messages': conversation.history(conv)})


@bp.post('/reset')
def humi_reset():
    """Forget the visitor's session binding. The transcript is retained for
    the team, but the browser starts clean."""
    data = _payload()
    sid = data.get('session_id')
    if sid:
        conv = _owned_conversation(sid)
        if conv:
            conv.conversation_state = '{}'
            db.session.commit()
    return jsonify({'success': True})


@bp.post('/brief')
def humi_brief():
    """Generate a solution brief. An explicit, separate call with a higher cap."""
    if not _check_rate(_client_key(), RATE_MAX_BRIEFS, scope='brief'):
        return jsonify({'success': False, 'message': 'Please wait a moment.'}), 429

    data = _payload()
    conv = _conversation_for(data)

    try:
        brief = conversation.generate_brief(conv)
    except conversation.HumiUnavailable:
        return jsonify({
            'success': False,
            'session_id': conv.session_id,
            'message': 'The AI service is unavailable, so a brief cannot be '
                       'generated right now. You can still send your enquiry.',
        }), 503
    except Exception:
        logger.exception('Humi brief failed')
        return jsonify({
            'success': False,
            'session_id': conv.session_id,
            'message': 'The brief could not be generated. Please try again.',
        }), 500

    return jsonify({
        'success': True,
        'session_id': conv.session_id,
        'title': brief.project_title,
        'brief': brief.brief_content,
    })


@bp.post('/lead')
def humi_lead():
    """Capture an enquiry. Validates, dedupes, persists, then notifies."""
    from services.form_service import FormService

    if not _check_rate(_client_key(), RATE_MAX_LEADS, scope='lead'):
        return jsonify({
            'success': False,
            'message': 'That is a lot of requests at once. Please wait a moment, '
                       'or email info@humisense.com.',
        }), 429

    data = _payload()

    name = (data.get('name') or '').strip()
    email = (data.get('email') or '').strip()
    if not name:
        return jsonify({'success': False, 'message': 'Please add your name.'}), 400
    if not email:
        return jsonify({'success': False, 'message': 'Please add your email.'}), 400
    if not FormService.validate_email(email):
        return jsonify({'success': False,
                        'message': 'That email address does not look right.'}), 400
    if not data.get('consent'):
        return jsonify({'success': False,
                        'message': 'Please confirm we may contact you.'}), 400

    phone = (data.get('phone') or '').strip()
    if phone and not FormService.validate_phone(phone):
        return jsonify({'success': False,
                        'message': 'That phone number does not look right.'}), 400

    conv = _conversation_for(data)

    clean = {
        'name': FormService.sanitize_input(name),
        'email': email,
        'company': FormService.sanitize_input(data.get('company') or ''),
        'phone': FormService.sanitize_input(phone),
        'requirements': FormService.sanitize_input(data.get('requirements') or ''),
        'consent': True,
    }

    lead, error, created = conversation.capture_lead(conv, clean)
    if error:
        return jsonify({'success': False, 'message': error}), 400

    if created:
        brief = (HumiProjectBrief.query
                 .filter_by(conversation_id=conv.id)
                 .order_by(HumiProjectBrief.id.desc())
                 .first())
        sent = notify_lead(lead, brief, conv)
    else:
        sent = bool(lead.email_sent)

    return jsonify({
        'success': True,
        'session_id': conv.session_id,
        'lead_id': lead.id,
        'notified': sent,
        'message': 'Thank you. Your enquiry is with the Humisense team.',
    })


@bp.post('/booking')
def humi_booking():
    """Book a consultation from inside the chat.

    The card and a plain message with an email address both land here, so the
    team gets the same structured record either way.
    """
    if not _check_rate(_client_key(), RATE_MAX_BOOKINGS, scope='booking'):
        return jsonify({
            'success': False,
            'message': 'That is a lot of requests at once. Please wait a moment, '
                       'or email info@humisense.com.',
        }), 429

    data = _payload()
    if not data.get('consent'):
        return jsonify({
            'success': False,
            'message': 'Please confirm we may contact you about this.',
        }), 400

    conv = _conversation_for(data)
    clean = {
        'name': FormService.sanitize_input(data.get('name') or ''),
        'email': (data.get('email') or '').strip(),
        'company': FormService.sanitize_input(data.get('company') or ''),
        'phone': FormService.sanitize_input(data.get('phone') or ''),
        'issue': FormService.sanitize_input(data.get('issue') or ''),
        'preferred_time': FormService.sanitize_input(data.get('preferred_time') or ''),
        'timezone': FormService.sanitize_input(data.get('timezone') or ''),
    }

    booking, error, created = booking_service.create(conv, clean)
    if error:
        return jsonify({
            'success': False,
            'session_id': conv.session_id,
            'message': error,
        }), 400

    return jsonify({
        'success': True,
        'session_id': conv.session_id,
        'booking_id': booking.id,
        'created': created,
        'message': (
            'Thank you. Your consultation request is with the Humisense team, '
            'and they will email you to confirm a time.'
            if created else
            'You are already in the queue with this email. The team will be in touch.'
        ),
    })


@bp.get('/health')
def humi_health():
    """Cheap readiness probe. Exposes no secrets."""
    return jsonify({
        'success': True,
        'ai_configured': llm.configured,
        'model': llm.model if llm.configured else None,
    })
