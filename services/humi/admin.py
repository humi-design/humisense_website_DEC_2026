"""Admin views for Humi.

Read-mostly and small on purpose: the brief asks for conversation review and
lead status, not a CRM. Every route is behind the site's existing
`admin_required` session guard, applied in app.py when these are registered.
"""

from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from flask import jsonify, redirect, render_template, request, url_for
from sqlalchemy import func

from extensions import db
from models import (HumiBooking, HumiConversation, HumiLead, HumiMessage,
                    HumiProjectBrief, HumiUsageLog)
from services.humi.conversation import get_state

LEAD_STATUSES = ['new', 'contacted', 'qualified', 'closed']
BOOKING_STATUSES = ['new', 'scheduled', 'done', 'cancelled']


def _same_origin():
    """Reject a state-changing request that a browser says came from elsewhere.

    The site has no CSRF token system, so this is the cheapest guard that does
    not require changing every existing form: browsers send Origin (or at least
    Referer) on form posts, and a forged cross-site post carries the attacker's
    origin. A request with neither header is allowed through so scripted and
    command-line use keeps working.
    """
    source = request.headers.get('Origin') or request.headers.get('Referer')
    if not source:
        return True
    return urlparse(source).netloc == request.host


def register(app, admin_required):
    """Attach the Humi admin routes to the app."""

    @app.route('/admin/humi')
    @admin_required
    def admin_humi():
        now = datetime.now(timezone.utc)
        week_ago = now - timedelta(days=7)

        conversations_total = HumiConversation.query.count()
        conversations_week = HumiConversation.query.filter(
            HumiConversation.created_at >= week_ago).count()
        leads_total = HumiLead.query.count()
        leads_new = HumiLead.query.filter_by(status='new').count()
        briefs_total = HumiProjectBrief.query.count()

        usage = db.session.query(
            func.count(HumiUsageLog.id),
            func.coalesce(func.sum(HumiUsageLog.prompt_tokens), 0),
            func.coalesce(func.sum(HumiUsageLog.completion_tokens), 0),
            func.coalesce(func.avg(HumiUsageLog.latency_ms), 0),
        ).first()
        failed = HumiUsageLog.query.filter_by(success=False).count()

        recent_conversations = (HumiConversation.query
                                .order_by(HumiConversation.updated_at.desc())
                                .limit(15).all())
        recent_leads = (HumiLead.query
                        .order_by(HumiLead.created_at.desc())
                        .limit(10).all())

        stats = {
            'conversations_total': conversations_total,
            'conversations_week': conversations_week,
            'leads_total': leads_total,
            'leads_new': leads_new,
            'briefs_total': briefs_total,
            'llm_calls': usage[0] or 0,
            'prompt_tokens': usage[1] or 0,
            'completion_tokens': usage[2] or 0,
            'avg_latency': int(usage[3] or 0),
            'failed_calls': failed,
        }

        return render_template('admin/humi.html',
                               stats=stats,
                               recent_conversations=recent_conversations,
                               recent_leads=recent_leads,
                               unread_leads_count=leads_new)

    @app.route('/admin/humi/conversation/<int:conversation_id>')
    @admin_required
    def admin_humi_conversation(conversation_id):
        conv = HumiConversation.query.get_or_404(conversation_id)
        messages = (HumiMessage.query
                    .filter_by(conversation_id=conv.id)
                    .order_by(HumiMessage.id.asc()).all())
        leads = (HumiLead.query
                 .filter_by(conversation_id=conv.id)
                 .order_by(HumiLead.created_at.desc()).all())
        briefs = (HumiProjectBrief.query
                  .filter_by(conversation_id=conv.id)
                  .order_by(HumiProjectBrief.created_at.desc()).all())
        return render_template('admin/humi_conversation.html',
                               conversation=conv,
                               messages=messages,
                               leads=leads,
                               briefs=briefs,
                               state=get_state(conv),
                               statuses=LEAD_STATUSES,
                               unread_leads_count=HumiLead.query.filter_by(status='new').count())

    @app.route('/admin/humi/leads')
    @admin_required
    def admin_humi_leads():
        status = request.args.get('status')
        query = HumiLead.query
        if status in LEAD_STATUSES:
            query = query.filter_by(status=status)
        leads = query.order_by(HumiLead.created_at.desc()).limit(200).all()
        counts = {s: HumiLead.query.filter_by(status=s).count() for s in LEAD_STATUSES}
        return render_template('admin/humi_leads.html',
                               leads=leads,
                               counts=counts,
                               current_status=status,
                               statuses=LEAD_STATUSES,
                               unread_leads_count=counts.get('new', 0))

    @app.route('/admin/humi/lead/<int:lead_id>/status', methods=['POST'])
    @admin_required
    def admin_humi_lead_status(lead_id):
        if not _same_origin():
            return jsonify({'success': False, 'message': 'Cross-site request refused'}), 403
        lead = HumiLead.query.get_or_404(lead_id)
        status = (request.form.get('status') or '').strip()
        if status not in LEAD_STATUSES:
            return jsonify({'success': False, 'message': 'Unknown status'}), 400
        lead.status = status
        note = (request.form.get('notes') or '').strip()
        if note:
            lead.notes = note[:2000]
        db.session.commit()
        return redirect(request.referrer or url_for('admin_humi_leads'))

    @app.route('/admin/humi/bookings')
    @admin_required
    def admin_humi_bookings():
        status = request.args.get('status')
        query = HumiBooking.query
        if status in BOOKING_STATUSES:
            query = query.filter_by(status=status)
        bookings = query.order_by(HumiBooking.created_at.desc()).limit(200).all()
        counts = {s: HumiBooking.query.filter_by(status=s).count()
                  for s in BOOKING_STATUSES}
        return render_template('admin/humi_bookings.html',
                               bookings=bookings,
                               counts=counts,
                               current_status=status,
                               statuses=BOOKING_STATUSES,
                               unread_leads_count=HumiLead.query.filter_by(status='new').count())

    @app.route('/admin/humi/booking/<int:booking_id>/status', methods=['POST'])
    @admin_required
    def admin_humi_booking_status(booking_id):
        if not _same_origin():
            return jsonify({'success': False, 'message': 'Cross-site request refused'}), 403
        booking = HumiBooking.query.get_or_404(booking_id)
        status = (request.form.get('status') or '').strip()
        if status not in BOOKING_STATUSES:
            return jsonify({'success': False, 'message': 'Unknown status'}), 400
        booking.status = status
        note = (request.form.get('notes') or '').strip()
        if note:
            booking.notes = note[:2000]
        db.session.commit()
        return redirect(request.referrer or url_for('admin_humi_bookings'))

    @app.route('/admin/humi/briefs')
    @admin_required
    def admin_humi_briefs():
        briefs = (HumiProjectBrief.query
                  .order_by(HumiProjectBrief.created_at.desc()).limit(100).all())
        return render_template('admin/humi_briefs.html',
                               briefs=briefs,
                               unread_leads_count=HumiLead.query.filter_by(status='new').count())
