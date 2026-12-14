"""Lead handling for Humi: notification email and delivery bookkeeping.

Reuses the site's existing EmailService so Humi does not introduce a second
mail path or a second set of credentials.
"""

import html
import logging

from extensions import db
from models import utc_now
from seo import SITE
from services.email_service import EmailService

logger = logging.getLogger(__name__)

NOTIFY_TO = SITE['email']


def _escape(value):
    return html.escape(value or '')


def build_notification(lead, brief=None, conversation=None):
    """Compose the internal notification. Plain and scannable."""
    rows = [
        ('Name', lead.name),
        ('Email', lead.email),
        ('Company', lead.company),
        ('Phone', lead.phone),
        ('Requirements', lead.requirements),
    ]
    if conversation is not None:
        rows.append(('Conversation', '#' + str(conversation.id)))

    body_rows = ''.join(
        '<tr><td style="padding:4px 12px 4px 0;color:#5c6572;vertical-align:top">%s</td>'
        '<td style="padding:4px 0">%s</td></tr>' % (_escape(label), _escape(value))
        for label, value in rows if value
    )

    brief_html = ''
    if brief and brief.brief_content:
        brief_html = (
            '<h3 style="margin:20px 0 6px;font-size:14px">Solution brief</h3>'
            '<pre style="white-space:pre-wrap;font:13px/1.6 inherit;color:#3d4652;'
            'background:#f4f2ef;padding:12px;border-radius:6px">%s</pre>'
            % _escape(brief.brief_content)
        )

    html_body = (
        '<div style="font-family:system-ui,-apple-system,Segoe UI,sans-serif;'
        'font-size:14px;color:#0d1117">'
        '<p style="margin:0 0 4px;font-size:12px;letter-spacing:.08em;'
        'text-transform:uppercase;color:#8a6410">Humi enquiry</p>'
        '<h2 style="margin:0 0 14px;font-size:18px">New enquiry from the website</h2>'
        '<table style="border-collapse:collapse">%s</table>%s'
        '<p style="margin:18px 0 0;font-size:12px;color:#5c6572">'
        'Sent by Humi, the AI Business Concierge. Reply directly to this email '
        'to reach the visitor.</p></div>'
        % (body_rows, brief_html)
    )

    text_lines = ['Humi enquiry', '']
    for label, value in rows:
        if value:
            text_lines.append('%s: %s' % (label, value))
    if brief and brief.brief_content:
        text_lines.extend(['', 'Solution brief:', brief.brief_content])
    text_body = '\n'.join(text_lines)

    subject = 'Humi enquiry: %s%s' % (
        lead.name or lead.email,
        (' (%s)' % lead.company) if lead.company else '',
    )
    return subject, html_body, text_body


def notify(lead, brief=None, conversation=None):
    """Send the internal notification. Records the outcome on the lead.

    A mail failure is recorded but never raised: the lead is already saved, and
    losing the notification must not lose the enquiry.
    """
    subject, html_body, text_body = build_notification(lead, brief, conversation)
    try:
        sent = EmailService.send_email(
            NOTIFY_TO, subject, html_body, text_body, email_type='humi')
    except Exception as exc:  # EmailService swallows its own errors, but be safe
        logger.warning('Humi notification failed: %s', exc)
        lead.email_sent = False
        lead.email_error = str(exc)[:300]
        db.session.commit()
        return False

    lead.email_sent = bool(sent)
    lead.email_error = None if sent else 'SMTP not configured or delivery failed'
    db.session.commit()
    return bool(sent)
