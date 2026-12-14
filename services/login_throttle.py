"""Login throttling.

A password is only as strong as the number of guesses an attacker is allowed.
Without this, the login form accepts unlimited attempts, so any weak or reused
password falls to a script in minutes.

State is kept in process memory: the deployment target is a single Passenger
process and offers no Redis. The counters therefore reset on restart, which is
an acceptable trade for a small admin surface.
"""

import time

from flask import current_app, request

# Failed attempts allowed per window before an account+IP pair is locked out.
MAX_FAILURES = 5
# How long a lockout lasts, and the window failures are counted over.
LOCKOUT_SECONDS = 15 * 60
# Hard ceiling per IP across all usernames, so rotating usernames does not help.
MAX_FAILURES_PER_IP = 20


def _store():
    store = current_app.extensions.get('login_throttle')
    if store is None:
        store = {}
        current_app.extensions['login_throttle'] = store
    return store


def _prune(store, now):
    if len(store) <= 5000:
        return
    for key in [k for k, (_, _, expiry) in store.items() if now > expiry]:
        store.pop(key, None)


def _keys(username):
    ip = request.remote_addr or 'unknown'
    # Usernames are case-insensitive at the throttle layer so that changing the
    # casing of a known account does not hand out a fresh budget of guesses.
    return f'u|{ip}|{(username or "").strip().lower()}', f'ip|{ip}'


def is_locked(username):
    """Return seconds remaining on a lockout, or 0 if the caller may try."""
    store = _store()
    now = time.time()
    for key in _keys(username):
        _, failures, expiry = store.get(key, (0, 0, 0))
        if failures >= _limit_for(key) and now < expiry:
            return int(expiry - now)
    return 0


def _limit_for(key):
    return MAX_FAILURES_PER_IP if key.startswith('ip|') else MAX_FAILURES


def record_failure(username):
    store = _store()
    now = time.time()
    _prune(store, now)
    for key in _keys(username):
        _, failures, expiry = store.get(key, (0, 0, 0))
        if now > expiry:
            failures, expiry = 0, now + LOCKOUT_SECONDS
        store[key] = (now, failures + 1, expiry)


def record_success(username):
    store = _store()
    for key in _keys(username):
        store.pop(key, None)
