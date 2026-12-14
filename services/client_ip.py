"""Resolve the caller's address for rate limiting and audit records.

The forwarded header is written by the client and can say anything, so
trusting it lets a script reset its own rate-limit bucket on every request and
plant a false address in the lead record. REMOTE_ADDR is set by the server that
accepted the connection and cannot be forged, so it is authoritative.

A reverse proxy in front of the app makes REMOTE_ADDR the proxy, which is why
the forwarded value is used only when TRUST_PROXY_HEADERS is switched on. Turn
it on only when every request really does arrive through a proxy that
overwrites the header.
"""
from flask import current_app, has_request_context, request


def client_ip():
    """Return the best available caller address."""
    if not has_request_context():
        return 'unknown'
    remote = request.remote_addr or 'unknown'
    if not current_app.config.get('TRUST_PROXY_HEADERS'):
        return remote
    forwarded = request.headers.get('X-Forwarded-For')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return remote
