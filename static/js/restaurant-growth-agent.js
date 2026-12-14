/* ==========================================================================
   RESTAURANT GROWTH AGENT — simulation engine
   ==========================================================================

   A self-contained sequencer for the homepage demonstration. No network, no
   dependencies, no globals. Everything it touches lives inside [data-rga].

   Design notes
   ------------
   * One source of truth: `stage` is an index into STAGES. Play, Step and
     Replay all move that index; the DOM is only ever a projection of it.
   * Pause is a flag, not a teardown. The pending timer is cleared so no log
     can land while paused, and Play resumes from the same index.
   * Two stages require a human decision (combo, campaign). Those stages hold
     the sequencer until the visitor approves or rejects, which is what keeps
     the "manager approval" step honest rather than decorative.
   * Wires are recomputed from live getBoundingClientRect positions, so the
     diagram is correct at any width without a hard-coded coordinate system.
   * All listeners hang off the root element and are registered once.
   ========================================================================== */

(function () {
    'use strict';

    var root = document.querySelector('[data-rga]');
    if (!root) return;

    /* ---------------------------------------------------------------------
       Copy and timing
       --------------------------------------------------------------------- */

    var NODES = ['qr', 'menu-ai', 'intel', 'trend', 'campaign', 'approval', 'whatsapp', 'analytics'];

    var LABELS = {
        'qr': 'QR Menu',
        'menu-ai': 'Menu AI',
        'intel': 'Customer Intelligence',
        'trend': 'Food Trend Agent',
        'campaign': 'Campaign Agent',
        'approval': 'Manager Approval',
        'whatsapp': 'WhatsApp Automation',
        'analytics': 'Growth Analytics'
    };

    /* Each stage is one beat of the story: which node lights up, what the
       console prints, and the status detail shown in the rail. `gate` marks a
       stage that waits for a human decision before it can complete. */
    var STAGES = [
        {
            node: 'qr',
            detail: 'A customer scans the table QR code and the menu opens.',
            logs: [
                ['system', 'Restaurant workflow initialized.'],
                ['qr', 'Customer scanned restaurant QR code.']
            ],
            after: function () { showPanel('qr'); }
        },
        {
            node: 'menu-ai',
            detail: 'The conversational menu answers a question about spicy dishes.',
            logs: [
                ['menu-ai', 'Conversational menu opened.'],
                ['customer', 'Exploring spicy food recommendations.'],
                ['menu-ai', 'Personalised combo suggested.']
            ],
            after: function () { showPanel('menu-ai'); seedChat(); }
        },
        {
            node: 'intel',
            detail: 'Interactions are aggregated into anonymous menu signals.',
            logs: [
                ['intelligence', 'Analysing customer interactions.'],
                ['intel', 'Menu signals aggregated. No individual attribution.']
            ],
            after: function () { showPanel('intel'); }
        },
        {
            node: 'trend',
            detail: 'The trend agent finds a combination opportunity and proposes a combo.',
            logs: [
                ['trend', 'Food combination opportunity identified.'],
                ['trend', 'Proposal raised for manager review.']
            ],
            after: function () { showPanel('trend'); },
            gate: 'combo'
        },
        {
            node: 'campaign',
            detail: 'A retention campaign is drafted for opted-in customers.',
            logs: [
                ['campaign', 'Preparing weekend retention campaign.'],
                ['campaign', 'Audience: opted-in customers with no recent visit.']
            ],
            after: function () { showPanel('campaign'); },
            gate: 'campaign'
        },
        {
            node: 'approval',
            detail: 'The manager decision is recorded and the workflow continues.',
            logs: [
                ['approval', 'Manager decision recorded.'],
                ['approval', 'Awaiting final sign-off before delivery.']
            ],
            after: function () { showPanel('approval'); }
        },
        {
            node: 'whatsapp',
            detail: 'The approved campaign is simulated through its delivery steps.',
            logs: [
                ['whatsapp', 'Campaign audience prepared.'],
                ['whatsapp', 'Message personalisation completed.'],
                ['whatsapp', 'Campaign simulation completed.']
            ],
            after: function () { showPanel('whatsapp'); runTrack(); }
        },
        {
            node: 'analytics',
            detail: 'Engagement and repeat-visit indicators update.',
            logs: [
                ['analytics', 'Performance indicators updated.'],
                ['system', 'Workflow complete. Simulation only.']
            ],
            after: function () { showPanel('analytics'); revealMetrics(); }
        }
    ];

    var STEP_MS = 1700;

    /* ---------------------------------------------------------------------
       State
       --------------------------------------------------------------------- */

    var stage = -1;          // index of the stage currently running
    var status = {};         // node -> waiting|processing|completed|approval|rejected
    var decisions = {};      // gate name -> 'approved' | 'rejected'
    var playing = false;
    var timer = null;
    var finished = false;
    var selected = null;     // node the visitor is inspecting
    var pinned = false;      // true while the visitor holds a node open
    var started = false;     // whether the run has begun at all

    /* ---------------------------------------------------------------------
       Element lookups
       --------------------------------------------------------------------- */

    var el = {
        stateLabel: root.querySelector('[data-rga-state-label]'),
        stateDetail: root.querySelector('[data-rga-state-detail]'),
        count: root.querySelector('[data-rga-count]'),
        log: root.querySelector('[data-rga-log]'),
        wires: root.querySelector('[data-rga-wires]'),
        flow: root.querySelector('[data-rga-flow]'),
        play: root.querySelector('[data-rga-play]'),
        playLabel: root.querySelector('[data-rga-play-label]'),
        pause: root.querySelector('[data-rga-pause]'),
        step: root.querySelector('[data-rga-step]'),
        replay: root.querySelector('[data-rga-replay]'),
        reset: root.querySelector('[data-rga-reset]')
    };

    var nodeEls = {};
    NODES.forEach(function (n) {
        nodeEls[n] = root.querySelector('[data-rga-node="' + n + '"]');
    });

    /* ---------------------------------------------------------------------
       Console
       --------------------------------------------------------------------- */

    function log(kind, text) {
        if (!el.log) return;
        var li = document.createElement('li');
        li.className = 'rga-log__line';
        li.setAttribute('data-kind', kind);
        var tag = document.createElement('span');
        tag.className = 'rga-log__tag';
        tag.textContent = '[' + kind.toUpperCase() + ']';
        var body = document.createElement('span');
        body.className = 'rga-log__text';
        body.textContent = text;
        li.appendChild(tag);
        li.appendChild(body);
        el.log.appendChild(li);
        el.log.scrollTop = el.log.scrollHeight;
    }

    function clearLog() {
        if (el.log) el.log.textContent = '';
    }

    /* ---------------------------------------------------------------------
       Node status
       --------------------------------------------------------------------- */

    function setStatus(node, value) {
        status[node] = value;
        var n = nodeEls[node];
        if (!n) return;
        n.setAttribute('data-status', value);
        var badge = n.querySelector('[data-rga-status]');
        if (badge) {
            badge.textContent = {
                waiting: 'Waiting',
                processing: 'Processing',
                completed: 'Completed',
                approval: 'Needs approval',
                rejected: 'Rejected'
            }[value] || value;
        }
    }

    function resetStatuses() {
        NODES.forEach(function (n) { setStatus(n, 'waiting'); });
    }

    /* ---------------------------------------------------------------------
       Panel switching
       --------------------------------------------------------------------- */

    function showPanel(node, force) {
        if (pinned && !force) return;
        selected = node;
        root.querySelectorAll('[data-rga-panel]').forEach(function (p) {
            p.hidden = p.getAttribute('data-rga-panel') !== node;
        });
        NODES.forEach(function (n) {
            if (nodeEls[n]) nodeEls[n].setAttribute('aria-current', n === node ? 'true' : 'false');
        });
        drawWires();
    }

    /* ---------------------------------------------------------------------
       Connectors

       Drawn from measured node geometry rather than fixed coordinates. Only
       the vertical layout has a single spine to connect; once the graph
       wraps, the wire layer is hidden by CSS.
       --------------------------------------------------------------------- */

    function drawWires() {
        if (!el.wires || !el.flow) return;

        var flowRect = el.flow.getBoundingClientRect();
        if (flowRect.width === 0) return;

        var ns = 'http://www.w3.org/2000/svg';
        el.wires.setAttribute('viewBox', '0 0 ' + flowRect.width + ' ' + flowRect.height);
        el.wires.textContent = '';

        for (var i = 0; i < NODES.length - 1; i++) {
            var a = nodeEls[NODES[i]];
            var b = nodeEls[NODES[i + 1]];
            if (!a || !b) continue;

            var ra = a.getBoundingClientRect();
            var rb = b.getBoundingClientRect();

            var x1 = ra.left - flowRect.left + ra.width / 2;
            var y1 = ra.bottom - flowRect.top;
            var x2 = rb.left - flowRect.left + rb.width / 2;
            var y2 = rb.top - flowRect.top;

            var path = document.createElementNS(ns, 'path');
            path.setAttribute('d', 'M' + x1 + ' ' + y1 + ' L' + x2 + ' ' + y2);
            if (status[NODES[i]] === 'completed') path.setAttribute('data-lit', '1');
            el.wires.appendChild(path);
        }
    }

    /* ---------------------------------------------------------------------
       Rail
       --------------------------------------------------------------------- */

    function setRail(state, detail) {
        if (el.stateLabel) el.stateLabel.textContent = state;
        if (el.stateDetail) el.stateDetail.textContent = detail;
    }

    function setCount() {
        if (!el.count) return;
        var done = Math.max(0, stage + 1);
        el.count.textContent = Math.min(done, STAGES.length) + ' / ' + STAGES.length;
    }

    /* ---------------------------------------------------------------------
       Stage runner
       --------------------------------------------------------------------- */

    function enterStage(index) {
        stage = index;
        pinned = false;
        var s = STAGES[index];

        // Complete whatever ran before this one.
        if (index > 0) {
            var prev = STAGES[index - 1].node;
            if (status[prev] === 'processing') setStatus(prev, 'completed');
        }

        setStatus(s.node, 'processing');
        root.setAttribute('data-state', playing ? 'running' : 'stepping');
        setRail(playing ? 'Running' : 'Stepped', s.detail);
        setCount();

        s.logs.forEach(function (l) { log(l[0], l[1]); });

        if (s.after) s.after();

        drawWires();

        if (s.gate) {
            // A gated stage parks here until the visitor decides.
            pause(true);
            root.setAttribute('data-state', 'paused');
            setRail('Needs approval', 'Waiting for the restaurant manager to approve or reject.');
            setStatus(s.node, 'approval');
            return;
        }

        if (playing) scheduleNext();
    }

    function scheduleNext() {
        clearTimeout(timer);
        timer = setTimeout(function () {
            if (!playing) return;
            advance();
        }, STEP_MS);
    }

    function advance() {
        if (stage >= STAGES.length - 1) {
            finish();
            return;
        }
        enterStage(stage + 1);
    }

    function finish() {
        finished = true;
        playing = false;
        var last = STAGES[STAGES.length - 1].node;
        setStatus(last, 'completed');
        root.setAttribute('data-state', 'done');
        setRail('Complete', 'Simulation finished. Replay to run it again.');
        setCount();
        syncControls();
        drawWires();
    }

    /* ---------------------------------------------------------------------
       Controls
       --------------------------------------------------------------------- */

    function pause(silent) {
        playing = false;
        clearTimeout(timer);
        timer = null;
        if (!silent) {
            root.setAttribute('data-state', 'paused');
            setRail('Paused', 'Workflow held. Press play to resume from this stage.');
        }
        syncControls();
    }

    function play() {
        if (finished) { reset(true); }

        playing = true;
        started = true;
        root.setAttribute('data-state', 'running');
        syncControls();

        if (stage < 0) {
            enterStage(0);
            return;
        }

        // Resuming mid-run: re-arm the timer from the current stage.
        var s = STAGES[stage];
        pinned = false;

        if (s.gate && !decisions[s.gate]) {
            setRail('Needs approval', 'Approve or reject the proposal to continue.');
            return;
        }

        // A decided gate is already complete; move straight past it.
        if (s.gate) {
            setRail('Running', s.detail);
            scheduleNext();
            return;
        }

        setStatus(s.node, 'processing');
        setRail('Running', s.detail);
        scheduleNext();
    }

    function step() {
        if (finished) { reset(true); }

        playing = false;
        clearTimeout(timer);
        timer = null;
        started = true;
        pinned = false;
        root.setAttribute('data-state', 'stepping');

        if (stage < 0) {
            enterStage(0);
        } else {
            var current = STAGES[stage];
            // If the current stage is a gate that has been decided, move on.
            if (current.gate && decisions[current.gate]) {
                advance();
            } else if (current.gate) {
                setRail('Needs approval', 'Approve or reject the proposal before stepping on.');
                return;
            } else {
                setStatus(current.node, 'completed');
                advance();
            }
        }
        syncControls();
    }

    function replay() {
        reset(true);
        play();
    }

    function reset(silent) {
        clearTimeout(timer);
        timer = null;
        playing = false;
        finished = false;
        started = false;
        stage = -1;
        decisions = {};
        selected = null;
        pinned = false;

        resetStatuses();
        clearLog();
        root.setAttribute('data-state', 'idle');

        // Reset the interactive panels.
        resetMenu();
        resetChat();
        resetProposal();
        resetTrack();
        resetMetrics();

        // Show the first panel so the component never renders an empty stage.
        showPanel('qr');

        setRail('Ready', 'Press play to run the workflow, or step through it stage by stage.');
        if (el.count) el.count.textContent = '0 / ' + STAGES.length;

        log('system', 'Console ready. Press play to start the workflow.');
        syncControls();
        drawWires();

        if (!silent) {
            setRail('Ready', 'Press play to run the workflow, or step through it stage by stage.');
        }
    }

    function syncControls() {
        if (el.play) {
            el.play.setAttribute('aria-pressed', playing ? 'true' : 'false');
            el.play.disabled = playing;
        }
        if (el.playLabel) el.playLabel.textContent = playing ? 'Running' : (finished ? 'Replay' : 'Play');
        if (el.pause) el.pause.disabled = !playing;
        if (el.step) el.step.disabled = playing;
    }

    /* ---------------------------------------------------------------------
       QR menu
       --------------------------------------------------------------------- */

    var menuList = root.querySelector('[data-rga-menu-list]');
    var menuEmpty = root.querySelector('[data-rga-menu-empty]');
    var menuSearch = root.querySelector('[data-rga-menu-search]');
    var catButtons = root.querySelectorAll('[data-rga-cat]');
    var activeCat = 'all';

    function filterMenu() {
        if (!menuList) return;
        var q = (menuSearch && menuSearch.value || '').trim().toLowerCase();
        var shown = 0;

        menuList.querySelectorAll('.rga-dish').forEach(function (dish) {
            var cat = dish.getAttribute('data-cat');
            var text = dish.textContent.toLowerCase();
            var okCat = activeCat === 'all' || cat === activeCat;
            var okText = !q || text.indexOf(q) !== -1;
            var show = okCat && okText;
            dish.hidden = !show;
            if (show) shown++;
        });

        if (menuEmpty) menuEmpty.hidden = shown !== 0;
    }

    function resetMenu() {
        activeCat = 'all';
        catButtons.forEach(function (b) {
            b.setAttribute('aria-pressed', b.getAttribute('data-rga-cat') === 'all' ? 'true' : 'false');
        });
        if (menuSearch) menuSearch.value = '';
        if (menuList) {
            menuList.querySelectorAll('.rga-dish').forEach(function (d) {
                d.hidden = false;
                d.removeAttribute('data-highlight');
            });
        }
        if (menuEmpty) menuEmpty.hidden = true;
    }

    /* ---------------------------------------------------------------------
       Conversational menu
       --------------------------------------------------------------------- */

    var chat = root.querySelector('[data-rga-chat]');
    var chatForm = root.querySelector('[data-rga-chat-form]');
    var chatInput = root.querySelector('[data-rga-chat-input]');

    var ANSWERS = {
        spicy: 'Try our Spicy Paneer Bowl. It\u2019s one of today\u2019s popular choices.',
        two: 'Our Weekend Combo includes two mains and beverages. Would you like to explore it?',
        cold: 'The Iced Lemon Tea is cold-brewed in-house and pairs well with the spicy bowls.',
        fallback: 'I can help with dishes, combos and drinks. Try asking what is spicy, what suits two people, or what is cold.'
    };

    function addBubble(text, mine) {
        if (!chat) return;
        var row = document.createElement('div');
        row.className = 'rga-chat__row ' + (mine ? 'rga-chat__row--me' : 'rga-chat__row--ai');

        if (!mine) {
            var av = document.createElement('span');
            av.className = 'rga-chat__avatar';
            av.setAttribute('aria-hidden', 'true');
            av.textContent = 'AI';
            row.appendChild(av);
        }

        var bubble = document.createElement('p');
        bubble.className = 'rga-chat__bubble';
        bubble.textContent = text;
        row.appendChild(bubble);
        chat.appendChild(row);
        chat.scrollTop = chat.scrollHeight;
    }

    function addTyping() {
        if (!chat) return null;
        var row = document.createElement('div');
        row.className = 'rga-chat__row rga-chat__row--ai';
        var av = document.createElement('span');
        av.className = 'rga-chat__avatar';
        av.setAttribute('aria-hidden', 'true');
        av.textContent = 'AI';
        var dots = document.createElement('span');
        dots.className = 'rga-chat__bubble rga-chat__typing';
        dots.setAttribute('aria-label', 'Assistant is typing');
        dots.innerHTML = '<span></span><span></span><span></span>';
        row.appendChild(av);
        row.appendChild(dots);
        chat.appendChild(row);
        chat.scrollTop = chat.scrollHeight;
        return row;
    }

    function ask(kind) {
        if (kind === 'spicy') {
            addBubble(ANSWERS.spicy, true);
        } else if (kind === 'two') {
            addBubble(ANSWERS.two, true);
        } else if (kind === 'cold') {
            addBubble(ANSWERS.cold, true);
        } else {
            addBubble(kind, true);
        }

        var typing = addTyping();
        setTimeout(function () {
            if (typing && typing.parentNode) typing.parentNode.removeChild(typing);
            var answer = ANSWERS[kind] || ANSWERS.fallback;
            addBubble(answer, false);
        }, 620);
    }

    function seedChat() {
        if (!chat) return;
        if (chat.getAttribute('data-seeded') === '1') return;
        chat.setAttribute('data-seeded', '1');
        addBubble(ANSWERS.spicy, true);
        var typing = addTyping();
        setTimeout(function () {
            if (typing && typing.parentNode) typing.parentNode.removeChild(typing);
            addBubble(ANSWERS.spicy, false);
        }, 700);
    }

    function resetChat() {
        if (!chat) return;
        chat.removeAttribute('data-seeded');
        chat.textContent = '';
        addBubble('Welcome to The Urban Table. What are you in the mood for?', false);
        if (chatInput) chatInput.value = '';
    }

    /* ---------------------------------------------------------------------
       Proposals and approvals
       --------------------------------------------------------------------- */

    function resetProposal() {
        ['combo', 'campaign'].forEach(function (key) {
            var verdict = root.querySelector('[data-rga-verdict="' + key + '"]');
            if (verdict) {
                verdict.hidden = true;
                verdict.textContent = '';
                verdict.removeAttribute('data-tone');
            }
            var actions = root.querySelector(
                key === 'combo' ? '[data-rga-proposal-actions]' : '[data-rga-campaign-actions]'
            );
            if (actions) {
                actions.hidden = false;
                actions.querySelectorAll('button').forEach(function (b) { b.disabled = false; });
            }
            var qs = root.querySelector('[data-rga-queue-state="' + key + '"]');
            if (qs) {
                qs.textContent = 'Pending';
                qs.removeAttribute('data-tone');
            }
        });
    }

    function decide(key, choice) {
        decisions[key] = choice;

        var verdict = root.querySelector('[data-rga-verdict="' + key + '"]');
        var actions = root.querySelector(
            key === 'combo' ? '[data-rga-proposal-actions]' : '[data-rga-campaign-actions]'
        );

        if (verdict) {
            verdict.hidden = false;
            verdict.textContent = choice === 'approved'
                ? (key === 'combo'
                    ? 'Combo approved. It is now available on the menu.'
                    : 'Campaign approved. Delivery can proceed.')
                : (key === 'combo'
                    ? 'Combo rejected. The menu stays unchanged and the trend agent keeps watching.'
                    : 'Campaign rejected. No message will be prepared for this audience.');
            verdict.setAttribute('data-tone', choice === 'approved' ? 'ok' : 'no');
        }

        if (actions) {
            actions.querySelectorAll('button').forEach(function (b) { b.disabled = true; });
        }

        var qs = root.querySelector('[data-rga-queue-state="' + key + '"]');
        if (qs) {
            qs.textContent = choice === 'approved' ? 'Approved' : 'Rejected';
            qs.setAttribute('data-tone', choice === 'approved' ? 'ok' : 'no');
        }

        if (choice === 'approved') {
            log(key === 'combo' ? 'trend' : 'campaign',
                key === 'combo' ? 'Combo approved by manager.' : 'Campaign approved by manager.');
        } else {
            log('halt', key === 'combo'
                ? 'Combo rejected by manager. Workflow continues.'
                : 'Campaign rejected by manager. Delivery skipped.');
        }

        // A decision releases the gate. The sequencer does not auto-resume
        // from a manual decision; the visitor stays in control.
        setStatus(key === 'combo' ? 'trend' : 'campaign',
            choice === 'approved' ? 'completed' : 'rejected');
        setRail('Ready', 'Decision recorded. Press play or step to continue.');
        root.setAttribute('data-state', 'paused');
        syncControls();
        drawWires();
    }

    /* ---------------------------------------------------------------------
       Delivery track
       --------------------------------------------------------------------- */

    function resetTrack() {
        root.querySelectorAll('[data-rga-track]').forEach(function (s) {
            s.removeAttribute('data-done');
        });
    }

    function runTrack() {
        var steps = root.querySelectorAll('[data-rga-track]');
        steps.forEach(function (s, i) {
            setTimeout(function () { s.setAttribute('data-done', '1'); }, 220 * (i + 1));
        });
    }

    /* ---------------------------------------------------------------------
       Metrics
       --------------------------------------------------------------------- */

    var METRICS = {
        menu: '1,284',
        recs: 'Spicy Paneer',
        campaign: '38%',
        redeem: '112',
        repeat: '+9 pts'
    };

    function revealMetrics() {
        Object.keys(METRICS).forEach(function (k) {
            var node = root.querySelector('[data-rga-metric="' + k + '"]');
            if (node) node.textContent = METRICS[k];
        });
    }

    function resetMetrics() {
        Object.keys(METRICS).forEach(function (k) {
            var node = root.querySelector('[data-rga-metric="' + k + '"]');
            if (node) node.textContent = '\u2014';
        });
    }

    /* ---------------------------------------------------------------------
       Events
       --------------------------------------------------------------------- */

    if (el.play) el.play.addEventListener('click', play);
    if (el.pause) el.pause.addEventListener('click', function () { pause(false); });
    if (el.step) el.step.addEventListener('click', step);
    if (el.replay) el.replay.addEventListener('click', replay);
    if (el.reset) el.reset.addEventListener('click', function () { reset(false); });

    NODES.forEach(function (n) {
        var node = nodeEls[n];
        if (!node) return;
        node.addEventListener('click', function () {
            // Inspecting a node while the run is live would be pointless: the
            // next auto-advance would replace the panel mid-read. Holding the
            // run here is also what makes an approval button reachable.
            if (playing) pause(true);
            pinned = true;
            showPanel(n, true);
            root.setAttribute('data-state', playing ? 'running' : 'paused');
            setRail('Inspecting', status[n] === 'waiting'
                ? LABELS[n] + ' has not run yet. Press play to reach it.'
                : LABELS[n] + ' \u2014 ' + (status[n] || 'waiting') + '.');
            syncControls();
        });
    });

    catButtons.forEach(function (b) {
        b.addEventListener('click', function () {
            activeCat = b.getAttribute('data-rga-cat');
            catButtons.forEach(function (o) {
                o.setAttribute('aria-pressed', o === b ? 'true' : 'false');
            });
            filterMenu();
        });
    });

    if (menuSearch) menuSearch.addEventListener('input', filterMenu);

    root.querySelectorAll('[data-ask]').forEach(function (b) {
        b.addEventListener('click', function () { ask(b.getAttribute('data-ask')); });
    });

    if (chatForm) {
        chatForm.addEventListener('submit', function (e) {
            e.preventDefault();
            var v = (chatInput && chatInput.value || '').trim();
            if (!v) return;
            var lower = v.toLowerCase();
            var kind = 'fallback';
            if (/spicy|hot|chilli|chili/.test(lower)) kind = 'spicy';
            else if (/two|2 people|couple|pair/.test(lower)) kind = 'two';
            else if (/cold|drink|beverage|tea/.test(lower)) kind = 'cold';
            ask(kind === 'fallback' ? v : kind);
            if (chatInput) chatInput.value = '';
        });
    }

    root.querySelectorAll('[data-rga-approve]').forEach(function (b) {
        b.addEventListener('click', function () {
            decide(b.getAttribute('data-rga-approve'), 'approved');
        });
    });

    root.querySelectorAll('[data-rga-reject]').forEach(function (b) {
        b.addEventListener('click', function () {
            decide(b.getAttribute('data-rga-reject'), 'rejected');
        });
    });

    /* Redraw wires when the layout changes. Resize is throttled to one frame
       and the observer is disconnected on unload. */
    var rafPending = false;
    function onResize() {
        if (rafPending) return;
        rafPending = true;
        requestAnimationFrame(function () {
            rafPending = false;
            drawWires();
        });
    }
    window.addEventListener('resize', onResize, { passive: true });

    /* Pause the simulation when the tab is hidden so timers never accumulate
       logs in the background. */
    document.addEventListener('visibilitychange', function () {
        if (document.hidden && playing) pause(true);
    });

    /* Start the run the first time the component scrolls into view. The
       observer disconnects after the first trigger. */
    if ('IntersectionObserver' in window) {
        var io = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting && !started) {
                    started = true;
                    io.disconnect();
                    setTimeout(play, 450);
                }
            });
        }, { threshold: 0.25 });
        io.observe(root);
    }

    /* ---------------------------------------------------------------------
       Boot
       --------------------------------------------------------------------- */

    reset(true);
    showPanel('qr', true);
    drawWires();
})();
