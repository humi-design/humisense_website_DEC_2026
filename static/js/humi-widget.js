/* ==========================================================================
   Humi — AI Business Concierge (frontend)

   Loaded with `defer` on every page except the homepage. Nothing here runs
   until the visitor opens the panel: the stylesheet, the conversation and the
   first network call are all deferred to that moment. No animation loops are
   started by this file — the ambient ring is CSS, and it stops with the
   document.
   ========================================================================== */
(function () {
    'use strict';

    var root = document.getElementById('humi');
    if (!root) { return; }

    var els = {
        launcher: document.getElementById('humi-launcher'),
        panel: document.getElementById('humi-panel'),
        close: document.getElementById('humi-close'),
        reset: document.getElementById('humi-reset'),
        log: document.getElementById('humi-log'),
        typing: document.getElementById('humi-typing'),
        noticeSlot: document.getElementById('humi-notice-slot'),
        composer: document.getElementById('humi-composer'),
        input: document.getElementById('humi-input'),
        send: document.getElementById('humi-send'),
        lead: document.getElementById('humi-lead'),
        leadCancel: document.getElementById('humi-lead-cancel'),
        leadSubmit: document.getElementById('humi-lead-submit')
    };

    var BOOK_CHIP = 'Book a consultation.';

    var WELCOME = {
        eyebrow: 'AI Business Concierge',
        title: 'Meet Humi.',
        text: 'Tell me what you\u2019re trying to achieve. Let\u2019s figure out how AI can make it happen.',
        chips: [
            'I want to automate my business.',
            'I have an idea for an AI solution.',
            'I need a custom AI agent.',
            BOOK_CHIP
        ]
    };

    var state = {
        open: false,
        booted: false,      // stylesheet + first view rendered
        busy: false,
        sessionId: null,
        leadOffered: false,
        leadShown: false,
        bookingShown: false,
        booked: false,
        submitted: false
    };

    var assetBase = root.getAttribute('data-asset-base') || '/static/';
    var apiBase = root.getAttribute('data-api-base') || '/api/humi';

    /* --- Asset loading --------------------------------------------------- */

    function loadStylesheet() {
        if (document.getElementById('humi-css')) { return; }
        var link = document.createElement('link');
        link.id = 'humi-css';
        link.rel = 'stylesheet';
        link.href = assetBase + 'css/humi-widget.css';
        document.head.appendChild(link);
    }

    /* --- Session --------------------------------------------------------- */

    function readSession() {
        try { return window.sessionStorage.getItem('humi-session'); }
        catch (e) { return null; }
    }

    function writeSession(id) {
        state.sessionId = id;
        try { window.sessionStorage.setItem('humi-session', id); } catch (e) { /* private mode */ }
    }

    /* --- Rendering ------------------------------------------------------- */

    function clearNotices() {
        els.noticeSlot.textContent = '';
    }

    function notice(message) {
        clearNotices();
        var p = document.createElement('p');
        p.className = 'humi__notice';
        p.setAttribute('role', 'status');
        p.textContent = message;
        els.noticeSlot.appendChild(p);
    }

    function scrollToEnd() {
        els.log.scrollTop = els.log.scrollHeight;
    }

    /* Humi's replies may contain a small subset of markdown: **bold** and
       bare URLs turned into links. Everything else is inserted as text, so a
       model that emits HTML cannot inject it. */
    function renderRichText(target, text) {
        var pattern = /(\*\*[^*]+\*\*|https?:\/\/[^\s)]+)/g;
        var last = 0;
        var match;
        while ((match = pattern.exec(text)) !== null) {
            if (match.index > last) {
                target.appendChild(document.createTextNode(text.slice(last, match.index)));
            }
            var token = match[0];
            if (token.charAt(0) === '*') {
                var strong = document.createElement('strong');
                strong.textContent = token.slice(2, -2);
                target.appendChild(strong);
            } else {
                var a = document.createElement('a');
                a.href = token;
                a.textContent = token;
                a.rel = 'noopener noreferrer';
                target.appendChild(a);
            }
            last = match.index + token.length;
        }
        if (last < text.length) {
            target.appendChild(document.createTextNode(text.slice(last)));
        }
    }

    function addMessage(role, text) {
        var div = document.createElement('div');
        div.className = 'humi__msg humi__msg--' + role;
        if (role === 'humi') { renderRichText(div, text); }
        else { div.textContent = text; }
        els.log.appendChild(div);
        scrollToEnd();
        return div;
    }

    function addCard(card) {
        var wrap = document.createElement('div');
        wrap.className = 'humi__card';

        var head = document.createElement('div');
        head.className = 'humi__card-head';
        var label = document.createElement('p');
        label.className = 'humi__card-label';
        label.textContent = 'Recommended';
        var title = document.createElement('h3');
        title.className = 'humi__card-title';
        title.textContent = card.title;
        head.appendChild(label);
        head.appendChild(title);

        var body = document.createElement('div');
        body.className = 'humi__card-body';
        if (card.description) {
            var desc = document.createElement('p');
            desc.className = 'humi__card-desc';
            desc.textContent = card.description;
            body.appendChild(desc);
        }
        if (card.points && card.points.length) {
            var ul = document.createElement('ul');
            ul.className = 'humi__card-list';
            card.points.forEach(function (point) {
                var li = document.createElement('li');
                li.textContent = point;
                ul.appendChild(li);
            });
            body.appendChild(ul);
        }

        wrap.appendChild(head);
        wrap.appendChild(body);

        if (card.slug) {
            var link = document.createElement('a');
            link.className = 'humi__card-link';
            link.href = '/' + card.slug;
            link.textContent = 'Explore ' + card.title + ' \u2192';
            wrap.appendChild(link);
        }

        if (card.workflow && card.workflow.length) {
            var flow = document.createElement('div');
            flow.className = 'humi__flow';
            card.workflow.forEach(function (step, i) {
                if (i > 0) {
                    var arrow = document.createElement('span');
                    arrow.className = 'humi__flow-arrow';
                    arrow.textContent = '\u2192';
                    arrow.setAttribute('aria-hidden', 'true');
                    flow.appendChild(arrow);
                }
                var chip = document.createElement('span');
                chip.className = 'humi__flow-step';
                chip.textContent = step;
                flow.appendChild(chip);
            });
            wrap.appendChild(flow);
        }

        els.log.appendChild(wrap);
        scrollToEnd();
    }

    /* --- Quick booking --------------------------------------------------- */

    function detectTimezone() {
        try {
            return Intl.DateTimeFormat().resolvedOptions().timeZone || '';
        } catch (e) { return ''; }
    }

    function addBookingCard(prefill) {
        prefill = prefill || {};
        if (state.bookingShown) { return; }
        state.bookingShown = true;

        var wrap = document.createElement('div');
        wrap.className = 'humi__card humi__card--booking';

        var head = document.createElement('div');
        head.className = 'humi__card-head';
        var label = document.createElement('p');
        label.className = 'humi__card-label';
        label.textContent = 'Quick booking';
        var title = document.createElement('h3');
        title.className = 'humi__card-title';
        title.textContent = 'Book a consultation';
        head.appendChild(label);
        head.appendChild(title);

        var body = document.createElement('div');
        body.className = 'humi__card-body';

        var desc = document.createElement('p');
        desc.className = 'humi__card-desc';
        desc.textContent = 'Share your details here and the Humisense team will confirm a time by email. No form to fill in elsewhere.';
        body.appendChild(desc);

        var form = document.createElement('form');
        form.className = 'humi__book';
        form.noValidate = true;

        function field(id, labelText, type, attrs) {
            var wrapEl = document.createElement('div');
            wrapEl.className = 'humi__field';
            var lab = document.createElement('label');
            lab.setAttribute('for', id);
            lab.textContent = labelText;
            var input = document.createElement('input');
            input.type = type;
            input.id = id;
            Object.keys(attrs || {}).forEach(function (k) {
                input.setAttribute(k, attrs[k]);
            });
            wrapEl.appendChild(lab);
            wrapEl.appendChild(input);
            return wrapEl;
        }

        var emailField = field('humi-book-email', 'Email', 'email',
            { autocomplete: 'email', maxlength: '120', required: 'required' });
        var phoneField = field('humi-book-phone', 'Phone (optional)', 'tel',
            { autocomplete: 'tel', maxlength: '20' });
        var nameField = field('humi-book-name', 'Name (optional)', 'text',
            { autocomplete: 'name', maxlength: '100' });

        form.appendChild(emailField);
        form.appendChild(phoneField);
        form.appendChild(nameField);

        var issueWrap = document.createElement('div');
        issueWrap.className = 'humi__field humi__field--wide';
        var issueLabel = document.createElement('label');
        issueLabel.setAttribute('for', 'humi-book-issue');
        issueLabel.textContent = 'What should we prepare for?';
        var issue = document.createElement('textarea');
        issue.id = 'humi-book-issue';
        issue.rows = 2;
        issue.maxLength = 2000;
        issueWrap.appendChild(issueLabel);
        issueWrap.appendChild(issue);
        form.appendChild(issueWrap);

        var timeField = field('humi-book-time', 'Preferred time (optional)', 'text',
            { placeholder: 'e.g. Tuesday morning', maxlength: '120' });
        form.appendChild(timeField);

        if (prefill.email) { document.getElementById('humi-book-email').value = prefill.email; }
        if (prefill.phone) { document.getElementById('humi-book-phone').value = prefill.phone; }
        if (prefill.issue) { issue.value = prefill.issue; }

        var consentWrap = document.createElement('label');
        consentWrap.className = 'humi__consent';
        var consent = document.createElement('input');
        consent.type = 'checkbox';
        consent.id = 'humi-book-consent';
        var consentText = document.createElement('span');
        consentText.textContent = 'I agree to be contacted by Humisense about this.';
        consentWrap.appendChild(consent);
        consentWrap.appendChild(consentText);
        form.appendChild(consentWrap);

        var actions = document.createElement('div');
        actions.className = 'humi__lead-actions';
        var submit = document.createElement('button');
        submit.type = 'submit';
        submit.className = 'humi__btn';
        submit.textContent = 'Book consultation';
        actions.appendChild(submit);
        form.appendChild(actions);

        var status = document.createElement('p');
        status.className = 'humi__book-status';
        status.setAttribute('role', 'status');
        form.appendChild(status);

        form.addEventListener('submit', function (event) {
            event.preventDefault();
            status.textContent = '';
            status.dataset.state = '';

            var emailValue = document.getElementById('humi-book-email').value.trim();
            if (!emailValue) {
                status.textContent = 'Please add an email so we can confirm the time.';
                status.dataset.state = 'error';
                return;
            }
            if (!consent.checked) {
                status.textContent = 'Please tick the consent box so we can reply.';
                status.dataset.state = 'error';
                return;
            }

            submit.disabled = true;
            status.textContent = 'Sending\u2026';

            post('/booking', {
                session_id: state.sessionId,
                name: document.getElementById('humi-book-name').value.trim(),
                email: emailValue,
                phone: document.getElementById('humi-book-phone').value.trim(),
                issue: document.getElementById('humi-book-issue').value.trim(),
                preferred_time: document.getElementById('humi-book-time').value.trim(),
                timezone: detectTimezone(),
                consent: true
            }).then(function (data) {
                if (data.session_id) { writeSession(data.session_id); }
                status.textContent = data.message || 'Thank you. The team will be in touch.';
                status.dataset.state = 'ok';
                form.querySelectorAll('input, textarea, button').forEach(function (el) {
                    if (el !== submit) { el.disabled = true; }
                });
                submit.textContent = 'Request sent';
                addMessage('humi', data.message || 'Thank you. The team will be in touch.');
            }).catch(function (err) {
                submit.disabled = false;
                status.textContent = (err.payload && err.payload.message) ||
                    'That did not go through. Please try again, or email info@humisense.com.';
                status.dataset.state = 'error';
            });
        });

        body.appendChild(form);
        wrap.appendChild(head);
        wrap.appendChild(body);
        els.log.appendChild(wrap);
        scrollToEnd();
        var first = document.getElementById('humi-book-email');
        if (first && !first.value) { first.focus(); }
    }

    function addChips(chips) {
        var wrap = document.createElement('div');
        wrap.className = 'humi__chips';
        chips.forEach(function (text) {
            var b = document.createElement('button');
            b.type = 'button';
            b.className = 'humi__chip';
            b.textContent = text;
            b.addEventListener('click', function () {
                wrap.remove();
                if (text === BOOK_CHIP) {
                    addBookingCard({});
                    return;
                }
                send(text);
            });
            wrap.appendChild(b);
        });
        els.log.appendChild(wrap);
        scrollToEnd();
    }

    function renderWelcome() {
        var wrap = document.createElement('div');
        wrap.className = 'humi__welcome';

        var eyebrow = document.createElement('p');
        eyebrow.className = 'humi__welcome-eyebrow';
        eyebrow.textContent = WELCOME.eyebrow;

        var title = document.createElement('h2');
        title.className = 'humi__welcome-title';
        title.textContent = WELCOME.title;

        var text = document.createElement('p');
        text.className = 'humi__welcome-text';
        text.textContent = WELCOME.text;

        wrap.appendChild(eyebrow);
        wrap.appendChild(title);
        wrap.appendChild(text);
        els.log.appendChild(wrap);

        addChips(WELCOME.chips);
    }

    function setBusy(busy) {
        state.busy = busy;
        els.typing.dataset.active = busy ? 'true' : 'false';
        els.send.disabled = busy || !els.input.value.trim();
        els.input.setAttribute('aria-busy', busy ? 'true' : 'false');
        if (busy) { scrollToEnd(); }
    }

    /* --- Opening --------------------------------------------------------- */

    function open() {
        if (state.open) { return; }
        state.open = true;
        root.dataset.open = 'true';
        root.dataset.state = 'open';
        els.launcher.setAttribute('aria-expanded', 'true');
        els.panel.hidden = false;

        loadStylesheet();

        if (!state.booted) {
            state.booted = true;
            renderWelcome();
            var saved = readSession();
            if (saved) {
                writeSession(saved);
                hydrate();
            }
        }

        window.setTimeout(function () { els.input.focus(); }, 220);
    }

    function close() {
        if (!state.open) { return; }
        state.open = false;
        root.dataset.open = 'false';
        root.dataset.state = 'idle';
        els.launcher.setAttribute('aria-expanded', 'false');
        els.launcher.focus();
        window.setTimeout(function () {
            if (!state.open) { els.panel.hidden = true; }
        }, 340);
    }

    /* --- Transport ------------------------------------------------------- */

    function post(path, payload) {
        return fetch(apiBase + path, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            },
            credentials: 'same-origin',
            body: JSON.stringify(payload)
        }).then(function (res) {
            return res.json().catch(function () { return {}; }).then(function (data) {
                if (!res.ok) {
                    var err = new Error(data.message || 'Request failed');
                    err.status = res.status;
                    err.payload = data;
                    throw err;
                }
                return data;
            });
        });
    }

    function hydrate() {
        post('/history', { session_id: state.sessionId }).then(function (data) {
            if (!data.messages || !data.messages.length) { return; }
            var welcome = els.log.querySelector('.humi__welcome');
            if (welcome) { welcome.remove(); }
            data.messages.forEach(function (m) {
                addMessage(m.role === 'user' ? 'visitor' : 'humi', m.content);
            });
        }).catch(function () { /* history is a nicety; ignore failures */ });
    }

    function send(text) {
        if (state.busy) { return; }
        text = (text || '').trim();
        if (!text) { return; }

        clearNotices();
        addMessage('visitor', text);
        els.input.value = '';
        autosize();
        setBusy(true);

        post('/message', { session_id: state.sessionId, message: text })
            .then(function (data) {
                if (data.session_id) { writeSession(data.session_id); }
                setBusy(false);
                if (data.reply) { addMessage('humi', data.reply); }
                if (data.recommendation) { addCard(data.recommendation); }
                if (data.booking) {
                    state.booked = true;
                    addMessage('humi',
                        'I have your details and passed them to the Humisense team.');
                }
                if (data.offered_lead && !state.leadShown) {
                    state.leadOffered = true;
                    showLead();
                }
                if (data.offer_booking && !state.bookingShown) {
                    addBookingCard({ issue: text });
                }
            })
            .catch(function (err) {
                setBusy(false);
                var msg = (err.payload && err.payload.message) ||
                    'Humi could not reply just now. Please try again in a moment.';
                notice(msg);
                if (err.status === 503) {
                    addMessage('humi',
                        'My AI connection is not available right now. You can still ' +
                        'send your enquiry to the Humisense team and they will reply by email.');
                    if (!state.leadShown) { showLead(); }
                }
            });
    }

    /* --- Lead form ------------------------------------------------------- */

    function showLead() {
        state.leadShown = true;
        els.lead.dataset.active = 'true';
        els.composer.hidden = true;
        var req = document.getElementById('humi-requirements');
        if (req && !req.value) {
            var firstVisitor = els.log.querySelector('.humi__msg--visitor');
            if (firstVisitor) { req.value = firstVisitor.textContent.slice(0, 2000); }
        }
        scrollToEnd();
    }

    function hideLead() {
        els.lead.dataset.active = 'false';
        els.composer.hidden = false;
        els.input.focus();
    }

    els.lead.addEventListener('submit', function (event) {
        event.preventDefault();
        if (state.submitted) { return; }

        var name = document.getElementById('humi-name').value.trim();
        var email = document.getElementById('humi-email').value.trim();
        var consent = document.getElementById('humi-consent').checked;

        if (!name || !email) {
            notice('Please add your name and business email.');
            return;
        }
        if (!consent) {
            notice('Please tick the consent box so we can reply.');
            return;
        }

        clearNotices();
        els.leadSubmit.disabled = true;
        els.leadSubmit.textContent = 'Sending\u2026';

        post('/lead', {
            session_id: state.sessionId,
            name: name,
            email: email,
            company: document.getElementById('humi-company').value.trim(),
            phone: document.getElementById('humi-phone').value.trim(),
            requirements: document.getElementById('humi-requirements').value.trim(),
            consent: true
        }).then(function () {
            state.submitted = true;
            els.lead.dataset.active = 'false';
            els.composer.hidden = false;
            addMessage('humi',
                'Thank you \u2014 your enquiry is with the Humisense team. ' +
                'They will reply to ' + email + ' shortly.');
            els.composer.hidden = true;
        }).catch(function (err) {
            els.leadSubmit.disabled = false;
            els.leadSubmit.textContent = 'Send enquiry';
            notice((err.payload && err.payload.message) ||
                'That did not send. Please try again.');
        });
    });

    els.leadCancel.addEventListener('click', hideLead);

    /* --- Composer -------------------------------------------------------- */

    function autosize() {
        els.input.style.height = 'auto';
        els.input.style.height = Math.min(els.input.scrollHeight, 104) + 'px';
    }

    els.input.addEventListener('input', function () {
        autosize();
        els.send.disabled = state.busy || !els.input.value.trim();
    });

    els.input.addEventListener('keydown', function (event) {
        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            if (!els.send.disabled) { send(els.input.value); }
        }
    });

    els.composer.addEventListener('submit', function (event) {
        event.preventDefault();
        send(els.input.value);
    });

    /* --- Controls -------------------------------------------------------- */

    els.launcher.addEventListener('click', open);
    els.close.addEventListener('click', close);

    els.reset.addEventListener('click', function () {
        if (state.busy) { return; }
        post('/reset', { session_id: state.sessionId }).catch(function () { /* local reset still applies */ });
        try { window.sessionStorage.removeItem('humi-session'); } catch (e) { /* ignore */ }
        state.sessionId = null;
        state.submitted = false;
        state.leadShown = false;
        state.leadOffered = false;
        state.bookingShown = false;
        state.booked = false;
        els.lead.dataset.active = 'false';
        els.composer.hidden = false;
        els.log.textContent = '';
        clearNotices();
        renderWelcome();
        els.input.focus();
    });

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && state.open) { close(); }
    });

    /* --- Cookie banner --------------------------------------------------- */

    /* The banner shares the launcher's corner and is narrow enough on a phone
       that the launcher would sit on top of Accept. While the banner is open
       the launcher steps aside, so the visitor can always make that choice. */
    var consentBanner = document.getElementById('consent-banner');

    function syncConsent() {
        var blocking = !!consentBanner && !consentBanner.hidden;
        root.dataset.consentOpen = blocking ? 'true' : 'false';
        /* Inline style, not a stylesheet rule: this sheet is lazy-loaded and
           would not be in effect yet at the moment the banner is showing. */
        els.launcher.style.display = blocking ? 'none' : '';
        if (blocking && state.open) { close(); }
    }

    if (consentBanner) {
        syncConsent();
        new MutationObserver(syncConsent).observe(consentBanner, {
            attributes: true,
            attributeFilter: ['hidden']
        });
    }

    /* --- Boot ------------------------------------------------------------ */

    /* The launcher is inert until the visitor asks for it; expose the opener
       so other pages can deep-link into Humi without loading the panel. */
    window.Humi = { open: open, close: close };
})();
