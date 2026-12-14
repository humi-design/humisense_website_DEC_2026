"""Conversation management for Humi.

Owns three things the brief is specific about:

1. Context economy — a turn sends the compacted summary, the last few turns
   and only the knowledge that matched. Never the whole transcript.
2. Structured state — facts the visitor actually gave us, so Humi stops
   asking what it already knows.
3. Summarisation on a budget — the older half of a long conversation is
   folded into a stored summary every N user messages, not every turn.
"""

import json
import logging
import re
import uuid

from extensions import db
from models import (HumiConversation, HumiLead, HumiMessage, HumiProjectBrief,
                    HumiUsageLog, utc_now)
from services.humi import knowledge, prompt
from services.humi.llm import LLMError, llm

logger = logging.getLogger(__name__)

# How many recent turns travel with the request. Six messages is three
# exchanges: enough for the model to hold the thread, small enough to stay
# cheap.
RECENT_MESSAGES = 6

# Summarise once the transcript passes this many user messages, and only
# when the count is a multiple of it, so summarisation is occasional.
SUMMARY_EVERY = 9

MAX_MESSAGE_CHARS = 1500


class RateLimited(Exception):
    """Raised when a session has sent too many messages in a short window."""


class HumiUnavailable(Exception):
    """Raised when the model cannot be reached or is not configured."""


# --- Session -------------------------------------------------------------

def new_session_id():
    return uuid.uuid4().hex


def get_or_create(session_id=None):
    """Resolve a conversation, creating one when needed."""
    if session_id:
        conversation = HumiConversation.query.filter_by(session_id=session_id).first()
        if conversation:
            return conversation
    conversation = HumiConversation(
        session_id=session_id or new_session_id(),
        conversation_state=json.dumps({}),
        message_count=0,
    )
    db.session.add(conversation)
    db.session.commit()
    return conversation


def get_state(conversation):
    try:
        return json.loads(conversation.conversation_state or '{}')
    except (ValueError, TypeError):
        return {}


def save_state(conversation, state):
    conversation.conversation_state = json.dumps(state)
    conversation.updated_at = utc_now()
    db.session.commit()


# --- Discovery -----------------------------------------------------------

# Cheap, deterministic extraction. This is not a second model call: it reads
# what the visitor already typed. Anything uncertain is simply left unset.
INDUSTRY_HINTS = {
    'manufacturing': ['manufactur', 'factory', 'production line', 'plant'],
    'industrial-distribution': ['distributor', 'distribution', 'wholesaler', 'stockist'],
    'wholesale': ['wholesale', 'b2b', 'trade supplier'],
    'professional-services': ['consultancy', 'accounting', 'law firm', 'agency', 'professional services'],
    'small-businesses': ['small business', 'sole trader', 'startup'],
}

CHALLENGE_HINTS = {
    'document processing': ['pdf', 'document', 'extract', 'data entry', 'spreadsheet', 'excel', 'scan'],
    'rfq handling': ['rfq', 'request for quote', 'tender', 'enquiry', 'inquiry'],
    'quotation preparation': ['quotation', 'quote', 'pricing', 'proposal'],
    'lead handling': ['lead', 'enquiry handling', 'follow up', 'follow-up', 'pipeline'],
    'customer support': ['support ticket', 'customer service', 'helpdesk', 'chat'],
    'sales operations': ['sales', 'crm', 'order'],
}

OUTCOME_HINTS = {
    'reduce manual work': ['manual', 'repetitive', 'admin', 'time consuming', 'hours'],
    'faster response': ['faster', 'speed', 'quick', 'turnaround', 'response time'],
    'reduce errors': ['error', 'mistake', 'accuracy', 'wrong'],
    'scale without hiring': ['scale', 'more volume', 'without hiring', 'headcount'],
    'cost reduction': ['cost', 'save money', 'cheaper', 'reduce cost'],
}


def extract_facts(text, state):
    """Fill in discovery fields from a visitor message.

    Only sets a field when a hint matches and the field is still empty, so the
    visitor is never asked for something they already told us.
    """
    lowered = (text or '').lower()
    changed = False

    if not state.get('industry'):
        for slug, hints in INDUSTRY_HINTS.items():
            if any(h in lowered for h in hints):
                state['industry'] = slug
                changed = True
                break

    if not state.get('challenge'):
        for label, hints in CHALLENGE_HINTS.items():
            if any(h in lowered for h in hints):
                state['challenge'] = label
                changed = True
                break

    if not state.get('desired_outcome'):
        for label, hints in OUTCOME_HINTS.items():
            if any(h in lowered for h in hints):
                state['desired_outcome'] = label
                changed = True
                break

    return changed


# --- Context -------------------------------------------------------------

def recent_messages(conversation, limit=RECENT_MESSAGES):
    rows = (HumiMessage.query
            .filter_by(conversation_id=conversation.id)
            .order_by(HumiMessage.id.desc())
            .limit(limit)
            .all())
    rows.reverse()
    return [{'role': m.role, 'content': m.content} for m in rows]


def build_messages(conversation, latest_text):
    """The exact message array sent to the model for a normal turn.

    Summary + recent turns + the new message. The new message is not yet
    stored, so it is appended here rather than read back.
    """
    messages = recent_messages(conversation)
    messages.append({'role': 'user', 'content': latest_text})
    return messages


def knowledge_for(text, state):
    """Retrieve only what this turn needs."""
    query = text
    if state.get('industry'):
        query += ' ' + state['industry'].replace('-', ' ')
    if state.get('challenge'):
        query += ' ' + state['challenge']
    return knowledge.retrieve(query, limit=2, max_chars=1100)


def catalogue_line():
    return [s['name'] for s in knowledge.service_catalogue()]


# --- Summarisation -------------------------------------------------------

def maybe_summarise(conversation):
    """Fold older turns into the stored summary, at most occasionally.

    Returns True when a summary call was made. Never raises: a failed summary
    must not fail the visitor's turn.
    """
    count = conversation.message_count or 0
    if count < SUMMARY_EVERY or count % SUMMARY_EVERY != 0:
        return False

    rows = (HumiMessage.query
            .filter_by(conversation_id=conversation.id)
            .order_by(HumiMessage.id.asc())
            .all())
    if len(rows) <= RECENT_MESSAGES:
        return False

    older = rows[:-RECENT_MESSAGES]
    transcript = '\n'.join('%s: %s' % (m.role, m.content) for m in older)
    if len(transcript) > 6000:
        transcript = transcript[-6000:]

    if not llm.configured:
        return False

    try:
        result = llm.summarize(transcript)
    except LLMError as exc:
        logger.info('Humi summary skipped: %s', exc)
        log_usage(conversation.id, 'summary', None, 0, 0, 0, False, str(exc)[:200])
        return False

    previous = conversation.conversation_summary or ''
    merged = result['content']
    if previous:
        merged = (previous + ' ' + merged)[-1200:]
    conversation.conversation_summary = merged
    db.session.commit()
    log_usage(conversation.id, 'summary', result['model'],
              result['prompt_tokens'], result['completion_tokens'],
              result['latency_ms'], True, None)
    return True


# --- Usage ---------------------------------------------------------------

def log_usage(conversation_id, kind, model, prompt_tokens, completion_tokens,
              latency_ms, success=True, error=None):
    db.session.add(HumiUsageLog(
        conversation_id=conversation_id,
        kind=kind,
        model=model,
        prompt_tokens=prompt_tokens or 0,
        completion_tokens=completion_tokens or 0,
        latency_ms=latency_ms or 0,
        success=success,
        error=(error or None) and error[:200],
    ))
    db.session.commit()


# --- The turn ------------------------------------------------------------

def record(conversation, role, content):
    db.session.add(HumiMessage(
        conversation_id=conversation.id, role=role, content=content))
    if role == 'user':
        conversation.message_count = (conversation.message_count or 0) + 1
    conversation.updated_at = utc_now()
    db.session.commit()


def handle_message(conversation, text):
    """Run one conversational turn: exactly one model call on the happy path.

    Returns (reply_text, recommendation_or_None, offered_lead_bool).
    Raises HumiUnavailable when the model cannot answer, so the caller can
    serve the fallback path without inventing a reply.
    """
    text = (text or '').strip()[:MAX_MESSAGE_CHARS]
    if not text:
        return '', None, False

    state = get_state(conversation)
    extract_facts(text, state)

    blocks = knowledge_for(text, state)
    messages = build_messages(conversation, text)
    system_prompt = prompt.build_system_prompt(
        blocks,
        summary=conversation.conversation_summary,
        state=state,
        catalogue=catalogue_line(),
    )

    if not llm.configured:
        record(conversation, 'user', text)
        save_state(conversation, state)
        raise HumiUnavailable('not configured')

    try:
        result = llm.reply(system_prompt, messages)
    except LLMError as exc:
        record(conversation, 'user', text)
        save_state(conversation, state)
        log_usage(conversation.id, 'reply', llm.model, 0, 0, 0, False, str(exc)[:200])
        raise HumiUnavailable(str(exc))

    reply = _clean_reply(result['content'])

    record(conversation, 'user', text)
    record(conversation, 'assistant', reply)

    conversation.llm_calls = (conversation.llm_calls or 0) + 1
    conversation.prompt_tokens = (conversation.prompt_tokens or 0) + result['prompt_tokens']
    conversation.completion_tokens = (conversation.completion_tokens or 0) + result['completion_tokens']
    db.session.commit()

    log_usage(conversation.id, 'reply', result['model'],
              result['prompt_tokens'], result['completion_tokens'],
              result['latency_ms'], True, None)

    # Recommendation is chosen from the state we already have, not from a
    # second model call.
    from services.humi.recommend import recommend_for
    recommendation = recommend_for(state)
    if recommendation and not state.get('recommended_solution'):
        state['recommended_solution'] = recommendation['slug']
        changed = True
    else:
        changed = False

    offered_lead = bool(recommendation and state.get('challenge'))
    state['lead_offered'] = offered_lead
    save_state(conversation, state)

    maybe_summarise(conversation)
    return reply, recommendation, offered_lead


def _clean_reply(text):
    """Trim model habits that break the house style."""
    text = (text or '').strip()
    # Strip a leading "Humi:" the model sometimes adds.
    text = re.sub(r'^\s*Humi\s*:\s*', '', text, flags=re.IGNORECASE)
    # Collapse triple newlines; the bubble is a single paragraph by design.
    text = re.sub(r'\n{3,}', '\n\n', text)
    if len(text) > 1200:
        cut = text[:1200]
        text = cut.rsplit(' ', 1)[0] + '…'
    return text


# --- Brief ---------------------------------------------------------------

def generate_brief(conversation, state=None):
    """Produce a project brief. A separate, explicit call with a higher cap."""
    state = state or get_state(conversation)
    blocks = knowledge_for(
        ' '.join(filter(None, [state.get('challenge'), state.get('industry'),
                               state.get('recommended_solution')])),
        state)
    system_prompt = prompt.build_brief_prompt(
        blocks,
        summary=conversation.conversation_summary,
        state=state,
    )
    messages = recent_messages(conversation, limit=8)
    if not messages:
        messages = [{'role': 'user', 'content': 'Please prepare the brief.'}]

    if not llm.configured:
        raise HumiUnavailable('not configured')

    try:
        result = llm.brief(system_prompt, messages)
    except LLMError as exc:
        log_usage(conversation.id, 'brief', llm.model, 0, 0, 0, False, str(exc)[:200])
        raise HumiUnavailable(str(exc))

    log_usage(conversation.id, 'brief', result['model'],
              result['prompt_tokens'], result['completion_tokens'],
              result['latency_ms'], True, None)

    title = state.get('recommended_solution') or 'AI solution brief'
    brief = HumiProjectBrief(
        conversation_id=conversation.id,
        project_title=str(title).replace('-', ' ').title()[:200],
        brief_content=result['content'],
    )
    db.session.add(brief)
    db.session.commit()
    return brief


# --- Lead ----------------------------------------------------------------

def capture_lead(conversation, data):
    """Store an enquiry. Validation happens in the caller; this persists.

    Returns (lead, error, created). `created` is False when the same visitor
    already sent this enquiry, so the caller can skip a second notification.
    """
    email = (data.get('email') or '').strip().lower()
    if not email:
        return None, 'Email is required', False

    existing = (HumiLead.query
                .filter_by(conversation_id=conversation.id, email=email)
                .first())
    if existing:
        return existing, None, False

    lead = HumiLead(
        conversation_id=conversation.id,
        name=(data.get('name') or '').strip()[:100],
        email=email[:120],
        company=(data.get('company') or '').strip()[:100] or None,
        phone=(data.get('phone') or '').strip()[:20] or None,
        requirements=(data.get('requirements') or '').strip()[:2000] or None,
        consent=bool(data.get('consent')),
        status='new',
    )
    db.session.add(lead)
    db.session.commit()

    # Attach the most recent brief to this lead so the team sees them together.
    brief = (HumiProjectBrief.query
             .filter_by(conversation_id=conversation.id, lead_id=None)
             .order_by(HumiProjectBrief.id.desc())
             .first())
    if brief:
        brief.lead_id = lead.id
        db.session.commit()

    return lead, None, True


def history(conversation, limit=50):
    rows = (HumiMessage.query
            .filter_by(conversation_id=conversation.id)
            .order_by(HumiMessage.id.asc())
            .limit(limit)
            .all())
    return [{'role': m.role, 'content': m.content} for m in rows]
