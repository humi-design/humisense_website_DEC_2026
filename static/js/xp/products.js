/* Five product demonstrations.
 *
 * Each demo is its own controller with its own state. They share only the tab
 * switcher. Nothing here talks to a server: every response is scripted, and
 * each panel says so.
 */
(function () {
    'use strict';
    var XP = window.XP;
    if (!XP) return;

    /* --- Tabs ------------------------------------------------------------ */

    XP.mount('demoTabs', function () {
        var root = XP.$('.xp-demos');
        if (!root) return;
        var tabs = XP.$$('[data-demo-tab]', root);
        var panels = XP.$$('[data-demo]', root);

        function show(key) {
            tabs.forEach(function (t) {
                var on = t.getAttribute('data-demo-tab') === key;
                t.classList.toggle('is-active', on);
                t.setAttribute('aria-selected', on ? 'true' : 'false');
                t.tabIndex = on ? 0 : -1;
            });
            panels.forEach(function (p) {
                var on = p.getAttribute('data-demo') === key;
                p.classList.toggle('is-active', on);
                if (on) p.removeAttribute('hidden');
                else p.setAttribute('hidden', '');
            });
            root.setAttribute('data-active-demo', key);
            /* Tell the demo controllers their panel is now visible. */
            document.dispatchEvent(new CustomEvent('xp:demo-shown', { detail: { key: key } }));
        }

        tabs.forEach(function (tab, i) {
            tab.addEventListener('click', function () { show(tab.getAttribute('data-demo-tab')); });
            tab.addEventListener('keydown', function (e) {
                var next = -1;
                if (e.key === 'ArrowRight') next = (i + 1) % tabs.length;
                else if (e.key === 'ArrowLeft') next = (i - 1 + tabs.length) % tabs.length;
                if (next >= 0) {
                    e.preventDefault();
                    show(tabs[next].getAttribute('data-demo-tab'));
                    tabs[next].focus();
                }
            });
        });
    });

    /* --- 1. Voice -------------------------------------------------------- */

    var VOICE_SCENARIOS = {
        demo: {
            caller: 'Inbound caller',
            intent: 'Meeting request — product demonstration',
            crm: 'Lead updated · Demo scheduled · Thu 11:00',
            lines: [
                ['caller', 'Can someone schedule a product demonstration?'],
                ['agent', 'Certainly. Would Thursday morning work for you?'],
                ['caller', 'Yes, around 11 AM.'],
                ['agent', "I've noted your preferred time. Let me confirm availability."],
                ['agent', 'Thursday 11:00 is open. I have booked it and sent a confirmation.'],
                ['caller', 'That works, thank you.']
            ]
        },
        support: {
            caller: 'Existing customer',
            intent: 'Support callback — invoice query',
            crm: 'Case created · Priority normal · Callback 14:30',
            lines: [
                ['caller', 'I need to talk to someone about an invoice.'],
                ['agent', 'I can arrange a callback. Is the query about a recent invoice?'],
                ['caller', 'Yes, the one from last week.'],
                ['agent', 'Understood. A specialist will call you at 14:30 today.'],
                ['caller', 'Perfect.']
            ]
        },
        quote: {
            caller: 'Prospect',
            intent: 'Quotation follow-up',
            crm: 'Opportunity updated · Quote Q-2041 · Follow-up sent',
            lines: [
                ['caller', 'I got a quote but I have a question about the lead time.'],
                ['agent', 'I can help with that. Which quote reference do you have?'],
                ['caller', 'Q-2041.'],
                ['agent', 'Thank you. That quote lists a four-week lead time. Would you like me to note your question for the sales team?'],
                ['caller', 'Yes please.'],
                ['agent', 'Noted. The sales team will follow up today.']
            ]
        }
    };

    XP.mount('demoVoice', function () {
        var panel = XP.$('[data-demo="voice"]');
        if (!panel) return;

        var waveEl = XP.$('[data-voice-wave]', panel);
        var transcriptEl = XP.$('[data-voice-transcript]', panel);
        var intentEl = XP.$('[data-voice-intent]', panel);
        var crmEl = XP.$('[data-voice-crm]', panel);
        var statusEl = XP.$('[data-voice-status]', panel);
        var timerEl = XP.$('[data-voice-timer]', panel);
        var callerEl = XP.$('[data-voice-caller]', panel);
        var selectEl = XP.$('[data-voice-scenario]', panel);
        var startBtn = XP.$('[data-voice-start]', panel);
        var replayBtn = XP.$('[data-voice-replay]', panel);

        /* 24 bars, animated by one ticker while a call is "live". */
        var BARS = 24;
        var bars = [];
        for (var i = 0; i < BARS; i++) {
            var b = document.createElement('span');
            b.className = 'xp-voice__bar';
            waveEl.appendChild(b);
            bars.push(b);
        }

        var seq = null;
        var timer = null;
        var seconds = 0;
        var running = false;
        var phase = 0;

        function setStatus(t) { if (statusEl) statusEl.textContent = t; }

        function reset() {
            if (seq) { seq.cancel(); seq = null; }
            clearInterval(timer);
            timer = null;
            seconds = 0;
            running = false;
            phase = 0;
            if (transcriptEl) transcriptEl.innerHTML = '';
            if (intentEl) intentEl.textContent = '—';
            if (crmEl) { crmEl.textContent = 'No update yet'; crmEl.classList.remove('is-on'); }
            if (timerEl) timerEl.textContent = '00:00';
            bars.forEach(function (x) { x.style.setProperty('--h', '8%'); });
            setStatus('Ready');
        }

        function tick() {
            var t = performance.now() / 1000;
            bars.forEach(function (x, idx) {
                var v = Math.abs(Math.sin(t * 2.4 + idx * 0.55)) * 0.7
                      + Math.abs(Math.sin(t * 5.1 + idx * 1.3)) * 0.3;
                x.style.setProperty('--h', (12 + v * 78).toFixed(1) + '%');
            });
        }

        var offLoop = null;
        function startWave() {
            if (offLoop) return;
            offLoop = XP.onTick(tick);
        }
        function stopWave() {
            if (offLoop) { offLoop(); offLoop = null; }
            bars.forEach(function (x) { x.style.setProperty('--h', '8%'); });
        }

        function addLine(who, text) {
            if (!transcriptEl) return;
            var d = document.createElement('div');
            d.className = 'xp-voice__line xp-voice__line--' + who;
            var tag = document.createElement('span');
            tag.className = 'xp-voice__who';
            tag.textContent = who === 'caller' ? 'Caller' : 'Agent';
            var p = document.createElement('span');
            p.className = 'xp-voice__said';
            p.textContent = text;
            d.appendChild(tag);
            d.appendChild(p);
            transcriptEl.appendChild(d);
            transcriptEl.scrollTop = transcriptEl.scrollHeight;
        }

        function play() {
            reset();
            var key = selectEl ? selectEl.value : 'demo';
            var sc = VOICE_SCENARIOS[key] || VOICE_SCENARIOS.demo;

            if (callerEl) callerEl.textContent = sc.caller;
            setStatus('Ringing');
            running = true;

            var steps = [[600, function () { setStatus('Connected'); }]];

            sc.lines.forEach(function (pair, idx) {
                steps.push([1600, function () {
                    addLine(pair[0], pair[1]);
                    if (idx === 0 && intentEl) intentEl.textContent = sc.intent;
                }]);
            });

            steps.push([900, function () {
                setStatus('Wrapping up');
                if (crmEl) { crmEl.textContent = sc.crm; crmEl.classList.add('is-on'); }
            }]);
            steps.push([800, function () {
                setStatus('Call complete');
                running = false;
                stopWave();
                clearInterval(timer);
            }]);

            if (XP.reduced()) {
                /* Render the whole conversation at once, no staged timing. */
                if (transcriptEl) transcriptEl.innerHTML = '';
                if (intentEl) intentEl.textContent = sc.intent;
                sc.lines.forEach(function (pair) { addLine(pair[0], pair[1]); });
                if (crmEl) { crmEl.textContent = sc.crm; crmEl.classList.add('is-on'); }
                setStatus('Call complete');
                return;
            }

            startWave();
            timer = setInterval(function () {
                seconds++;
                if (timerEl) {
                    timerEl.textContent = ('0' + Math.floor(seconds / 60)).slice(-2) + ':' +
                        ('0' + (seconds % 60)).slice(-2);
                }
            }, 1000);

            seq = XP.sequence(steps);
        }

        if (startBtn) startBtn.addEventListener('click', play);
        if (replayBtn) replayBtn.addEventListener('click', play);
        if (selectEl) selectEl.addEventListener('change', function () { reset(); play(); });

        /* Stop the waveform when the panel is hidden or the tab changes. */
        document.addEventListener('xp:demo-shown', function (e) {
            if (e.detail.key !== 'voice') stopWave();
        });

        reset();
        /* Show a settled example so the panel is never empty. */
        if (XP.reduced()) play();
    });

    /* --- 2. Sentinel Chat ------------------------------------------------ */

    var CHAT_ANSWERS = [
        {
            test: /renewal|window|policy/i,
            answer: 'The renewal window opens 60 days before the contract end date and closes 14 days before. Renewals inside the window keep the existing rate.',
            ctx: ['Support policy v4 · §2.1 Renewal window', 'Support policy v4 · §2.3 Rate protection']
        },
        {
            test: /dispute|invoice|charge/i,
            answer: 'Raise a dispute from the invoice view within 30 days of issue. The account is placed on hold while the dispute is reviewed.',
            ctx: ['Support policy v4 · §5.2 Disputes', 'Product handbook.pdf · p.41 Billing']
        },
        {
            test: /pricing|price|cost|sheet/i,
            answer: 'The current pricing sheet is the file "Pricing sheet" in the knowledge sources. Tiered rates apply from 25 units.',
            ctx: ['Pricing sheet · Tiers 1–3']
        },
        {
            test: /onboard|setup|start/i,
            answer: 'Onboarding is three steps: account verification, data import, and a review call. Most teams complete verification the same day.',
            ctx: ['Product handbook.pdf · p.12 Onboarding']
        }
    ];

    XP.mount('demoChat', function () {
        var panel = XP.$('[data-demo="chat"]');
        if (!panel) return;

        var thread = XP.$('[data-chat-thread]', panel);
        var form = XP.$('[data-chat-form]', panel);
        var field = XP.$('[data-chat-field]', panel);
        var context = XP.$('[data-chat-context]', panel);
        var suggest = XP.$('[data-chat-suggest]', panel);
        var list = XP.$('[data-chat-list]', panel);

        function bubble(who, text) {
            var d = document.createElement('div');
            d.className = 'xp-msg xp-msg--' + who;
            var p = document.createElement('p');
            p.textContent = text;
            d.appendChild(p);
            thread.appendChild(d);
            thread.scrollTop = thread.scrollHeight;
            return d;
        }

        function renderContext(items) {
            if (!context) return;
            context.innerHTML = '';
            items.forEach(function (t) {
                var p = document.createElement('div');
                p.className = 'xp-chat__ctxitem';
                p.textContent = t;
                context.appendChild(p);
            });
        }

        function answer(q) {
            var hit = null;
            for (var i = 0; i < CHAT_ANSWERS.length; i++) {
                if (CHAT_ANSWERS[i].test.test(q)) { hit = CHAT_ANSWERS[i]; break; }
            }
            if (!hit) {
                hit = {
                    answer: 'I could not find that in the indexed documents. A human agent can pick this up, or rephrase the question.',
                    ctx: ['No passage above the relevance threshold']
                };
            }

            var thinking = bubble('bot', 'Retrieving…');
            thinking.classList.add('is-thinking');

            setTimeout(function () {
                thinking.remove();
                renderContext(hit.ctx);
                var d = bubble('bot', hit.answer);
                var meta = document.createElement('span');
                meta.className = 'xp-msg__meta';
                meta.textContent = hit.ctx.length + ' passage' + (hit.ctx.length === 1 ? '' : 's') + ' cited';
                d.appendChild(meta);
            }, XP.reduced() ? 0 : 700);
        }

        function send(q) {
            if (!q) return;
            bubble('user', q);
            answer(q);
        }

        if (form) {
            form.addEventListener('submit', function (e) {
                e.preventDefault();
                var q = (field && field.value || '').trim();
                if (!q) return;
                if (field) field.value = '';
                send(q);
            });
        }

        if (suggest) {
            XP.$$('.xp-chip--btn', suggest).forEach(function (b) {
                b.addEventListener('click', function () { send(b.textContent.trim()); });
            });
        }

        if (list) {
            XP.$$('.xp-chat__item', list).forEach(function (item) {
                item.addEventListener('click', function () {
                    XP.$$('.xp-chat__item', list).forEach(function (x) { x.classList.remove('is-active'); });
                    item.classList.add('is-active');
                    if (thread) thread.innerHTML = '';
                    bubble('bot', 'Started a new thread: ' + item.textContent.trim() + '. What would you like to know?');
                    if (context) context.innerHTML = '<p class="xp-chat__empty">Ask a question to see which passages are retrieved.</p>';
                });
            });
        }
    });

    /* --- 3. Agent Studio ------------------------------------------------- */

    var STUDIO_NODES = {
        0: { type: 'Trigger', name: 'New email', props: [['Event', 'mailbox.message.received'], ['Filter', 'subject contains "quote"'], ['Retries', '3']] },
        1: { type: 'AI agent', name: 'Classify request', props: [['Model', 'configured LLM'], ['Task', 'classify into RFQ / support / other'], ['Temperature', '0.1'], ['Max steps', '4']] },
        2: { type: 'Research', name: 'Look up account', props: [['Tool', 'CRM search'], ['Input', 'sender domain'], ['Fallback', 'create provisional record']] },
        3: { type: 'Tool', name: 'Write to CRM', props: [['Operation', 'upsert opportunity'], ['Fields', 'stage, owner, summary'], ['Idempotent', 'yes']] },
        4: { type: 'Condition', name: 'Confidence > 0.8', props: [['Expression', 'confidence >= 0.8'], ['True branch', 'Send response'], ['False branch', 'Human approval']] },
        5: { type: 'Human', name: 'Approve reply', props: [['Approver', 'operations queue'], ['SLA', 'same business day'], ['Blocks', 'output']] },
        6: { type: 'Output', name: 'Send response', props: [['Channel', 'email reply'], ['Template', 'quote-ack'], ['Log', 'full trace']] }
    };

    /* Execution order for the sample run. */
    var STUDIO_RUN = [0, 1, 2, 4, 5, 6];

    XP.mount('demoStudio', function () {
        var panel = XP.$('[data-demo="studio"]');
        if (!panel) return;

        var nodes = XP.$$('[data-snode]', panel);
        var props = XP.$('[data-studio-props]', panel);
        var logEl = XP.$('[data-studio-log]', panel);
        var runBtn = XP.$('[data-studio-run]', panel);
        var resetBtn = XP.$('[data-studio-reset]', panel);
        var wires = XP.$$('[data-studio-wire]', panel);

        function showProps(i) {
            var n = STUDIO_NODES[i];
            if (!n || !props) return;
            props.innerHTML = '';
            var head = document.createElement('div');
            head.className = 'xp-studio__prophead';
            head.innerHTML = '<span class="xp-snode__type"></span><span class="xp-studio__propname"></span>';
            head.querySelector('.xp-snode__type').textContent = n.type;
            head.querySelector('.xp-studio__propname').textContent = n.name;
            props.appendChild(head);

            var dl = document.createElement('dl');
            dl.className = 'xp-studio__dl';
            n.props.forEach(function (pair) {
                var dt = document.createElement('dt');
                dt.textContent = pair[0];
                var dd = document.createElement('dd');
                dd.textContent = pair[1];
                dl.appendChild(dt);
                dl.appendChild(dd);
            });
            props.appendChild(dl);
        }

        function select(i) {
            nodes.forEach(function (n) {
                n.classList.toggle('is-selected', +n.getAttribute('data-snode') === i);
            });
            showProps(i);
        }

        nodes.forEach(function (n) {
            n.addEventListener('click', function () {
                select(+n.getAttribute('data-snode'));
            });
        });

        function clearRun() {
            nodes.forEach(function (n) { n.classList.remove('is-run', 'is-done'); });
            wires.forEach(function (w) { w.classList.remove('is-run'); });
            if (logEl) logEl.innerHTML = '';
        }

        function run() {
            clearRun();
            if (!logEl) return;
            var stepMs = XP.reduced() ? 0 : 520;

            STUDIO_RUN.forEach(function (idx, k) {
                setTimeout(function () {
                    nodes.forEach(function (n) {
                        if (+n.getAttribute('data-snode') === idx) n.classList.add('is-run');
                    });
                    var w = wires[k];
                    if (w) w.classList.add('is-run');

                    var d = document.createElement('div');
                    d.className = 'xp-studio__logline';
                    var n = STUDIO_NODES[idx];
                    d.textContent = String(k + 1).padStart(2, '0') + ' · ' + n.type + ' · ' + n.name;
                    logEl.appendChild(d);
                    logEl.scrollTop = logEl.scrollHeight;

                    setTimeout(function () {
                        nodes.forEach(function (x) {
                            if (+x.getAttribute('data-snode') === idx) {
                                x.classList.remove('is-run');
                                x.classList.add('is-done');
                            }
                        });
                    }, stepMs * 0.6);
                }, k * stepMs);
            });

            setTimeout(function () {
                var d = document.createElement('div');
                d.className = 'xp-studio__logline is-final';
                d.textContent = 'Workflow complete · 6 of 7 nodes executed';
                logEl.appendChild(d);
            }, STUDIO_RUN.length * stepMs);
        }

        if (runBtn) runBtn.addEventListener('click', run);
        if (resetBtn) resetBtn.addEventListener('click', clearRun);

        select(1);
        if (XP.reduced()) {
            /* Settle the graph so it is not empty under reduced motion. */
            nodes.forEach(function (n) { n.classList.add('is-done'); });
        }
    });

    /* --- 4. Analytics AI ------------------------------------------------- */

    var TREND = [58, 62, 66, 71, 68, 74, 79, 83, 80, 86, 90, 84];
    var ANOMALY_INDEX = 10;

    var ANALYTICS_ANSWERS = [
        {
            test: /decline|drop|down|fell|why.*(sales|revenue)/i,
            body: 'Revenue fell 8.4% against last month, and the decline is concentrated rather than broad. North dropped 12.0% and West 6.2%, while South and East both grew. The North fall accounts for roughly two thirds of the total gap, so it is the first place to look.',
            follow: 'Worth checking: order count in North for the last two weeks, and whether a large account churned.'
        },
        {
            test: /region|grew|fastest|grow/i,
            body: 'South grew fastest at +4.1%, followed by East at +1.8%. North and West both contracted, which is why the headline figure is negative despite two regions growing.',
            follow: 'South is small in absolute terms, so its growth rate overstates its contribution to total revenue.'
        },
        {
            test: /anomal/i,
            body: 'Two anomalies are flagged: North revenue and West revenue. Both sit outside the expected band for their recent trend, and both are negative, which is why they are shown together.',
            follow: 'An anomaly is a statistical flag, not a diagnosis — it needs a human to confirm the cause.'
        }
    ];

    XP.mount('demoAnalytics', function () {
        var panel = XP.$('[data-demo="analytics"]');
        if (!panel) return;

        var lineEl = XP.$('[data-chart-line]', panel);
        var areaEl = XP.$('[data-chart-area]', panel);
        var anomalyEl = XP.$('[data-chart-anomaly]', panel);
        var gridEl = XP.$('.xp-chart__grid', panel);
        var qEl = XP.$('[data-analytics-q]', panel);
        var runBtn = XP.$('[data-analytics-run]', panel);
        var insight = XP.$('[data-analytics-insight]', panel);
        var insightBody = XP.$('[data-analytics-insightbody]', panel);
        var suggest = XP.$('[data-analytics-suggest]', panel);

        var W = 600, H = 180, PAD = 16;

        function drawChart() {
            if (!lineEl) return;
            var min = Math.min.apply(null, TREND);
            var max = Math.max.apply(null, TREND);
            var span = max - min || 1;
            var pts = TREND.map(function (v, i) {
                var x = PAD + (i / (TREND.length - 1)) * (W - PAD * 2);
                var y = H - PAD - ((v - min) / span) * (H - PAD * 2);
                return [x, y];
            });

            var d = pts.map(function (p, i) { return (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join(' ');
            lineEl.setAttribute('d', d);
            if (areaEl) {
                areaEl.setAttribute('d', d + ' L' + pts[pts.length - 1][0].toFixed(1) + ' ' + (H - PAD) +
                    ' L' + pts[0][0].toFixed(1) + ' ' + (H - PAD) + ' Z');
            }
            if (anomalyEl) {
                var a = pts[ANOMALY_INDEX] || pts[0];
                anomalyEl.setAttribute('cx', a[0]);
                anomalyEl.setAttribute('cy', a[1]);
                anomalyEl.setAttribute('r', 7);
            }
            if (gridEl) {
                gridEl.innerHTML = '';
                var svgNS = 'http://www.w3.org/2000/svg';
                for (var g = 0; g < 4; g++) {
                    var ln = document.createElementNS(svgNS, 'line');
                    var y = PAD + (g / 3) * (H - PAD * 2);
                    ln.setAttribute('x1', PAD);
                    ln.setAttribute('x2', W - PAD);
                    ln.setAttribute('y1', y);
                    ln.setAttribute('y2', y);
                    ln.setAttribute('stroke', 'currentColor');
                    ln.setAttribute('stroke-opacity', '0.1');
                    gridEl.appendChild(ln);
                }
            }
        }

        function answer(q) {
            var hit = null;
            for (var i = 0; i < ANALYTICS_ANSWERS.length; i++) {
                if (ANALYTICS_ANSWERS[i].test.test(q)) { hit = ANALYTICS_ANSWERS[i]; break; }
            }
            if (!hit) hit = {
                body: 'I can answer questions about revenue, regions and flagged anomalies in this sample set. Try asking why sales declined, or which region grew fastest.',
                follow: ''
            };
            if (!insight || !insightBody) return;
            insightBody.innerHTML = '';
            var p = document.createElement('p');
            p.textContent = hit.body;
            insightBody.appendChild(p);
            if (hit.follow) {
                var f = document.createElement('p');
                f.className = 'xp-analytics__follow';
                f.textContent = hit.follow;
                insightBody.appendChild(f);
            }
            insight.removeAttribute('hidden');
        }

        if (runBtn) runBtn.addEventListener('click', function () {
            answer((qEl && qEl.value) || 'Why did sales decline this month?');
        });
        if (qEl) qEl.addEventListener('keydown', function (e) {
            if (e.key === 'Enter') { e.preventDefault(); answer(qEl.value); }
        });
        if (suggest) {
            XP.$$('.xp-chip--btn', suggest).forEach(function (b) {
                b.addEventListener('click', function () {
                    if (qEl) qEl.value = b.textContent.trim();
                    answer(b.textContent.trim());
                });
            });
        }

        drawChart();
    });

    /* --- 5. Research Assistant ------------------------------------------- */

    XP.mount('demoResearch', function () {
        var panel = XP.$('[data-demo="research"]');
        if (!panel) return;

        var qEl = XP.$('[data-research-q]', panel);
        var runBtn = XP.$('[data-research-run]', panel);
        var progress = XP.$('[data-research-progress]', panel);
        var bar = XP.$('[data-research-bar]', panel);
        var stageEl = XP.$('[data-research-stage]', panel);
        var summary = XP.$('[data-research-summary]', panel);
        var summaryBody = XP.$('[data-research-summarybody]', panel);
        var hypList = XP.$('[data-research-hyp]', panel);
        var citenet = XP.$('[data-citenet]', panel);

        function drawCiteNet() {
            if (!citenet) return;
            var svgNS = 'http://www.w3.org/2000/svg';
            citenet.innerHTML = '';
            var hub = [120, 100];
            var leaves = [[45, 45], [45, 100], [45, 155], [195, 60], [195, 140]];
            leaves.forEach(function (p) {
                var ln = document.createElementNS(svgNS, 'path');
                ln.setAttribute('d', 'M' + hub[0] + ' ' + hub[1] + ' L' + p[0] + ' ' + p[1]);
                ln.setAttribute('stroke', 'currentColor');
                ln.setAttribute('stroke-opacity', '0.25');
                ln.setAttribute('stroke-width', '1');
                ln.setAttribute('fill', 'none');
                citenet.appendChild(ln);
            });
            leaves.forEach(function (p) {
                var c = document.createElementNS(svgNS, 'circle');
                c.setAttribute('cx', p[0]);
                c.setAttribute('cy', p[1]);
                c.setAttribute('r', 4);
                c.setAttribute('fill', 'currentColor');
                c.setAttribute('fill-opacity', '0.45');
                citenet.appendChild(c);
            });
            var h = document.createElementNS(svgNS, 'circle');
            h.setAttribute('cx', hub[0]);
            h.setAttribute('cy', hub[1]);
            h.setAttribute('r', 8);
            h.setAttribute('fill', 'currentColor');
            h.setAttribute('fill-opacity', '0.85');
            citenet.appendChild(h);
        }

        var STAGES = ['Searching index…', 'Reading 3 papers…', 'Extracting claims…', 'Building citation map…', 'Synthesising…'];

        function search() {
            if (progress) progress.removeAttribute('hidden');
            if (summary) summary.setAttribute('hidden', '');

            var i = 0;
            var stepMs = XP.reduced() ? 0 : 420;

            function advance() {
                if (i >= STAGES.length) {
                    if (progress) progress.setAttribute('hidden', '');
                    finish();
                    return;
                }
                if (stageEl) stageEl.textContent = STAGES[i];
                if (bar) bar.style.width = Math.round(((i + 1) / STAGES.length) * 100) + '%';
                i++;
                setTimeout(advance, stepMs);
            }
            advance();
        }

        function finish() {
            if (!summary || !summaryBody) return;
            summaryBody.textContent =
                'Across the three retrieved records, the consistent pattern is that multi-agent systems ' +
                'resolve conflicting tool output by introducing an explicit arbitration step rather than ' +
                'letting agents overwrite each other. Two of the three describe a supervisor that validates ' +
                'before commit; the third measures how often contradictions occur without one.';
            if (hypList) {
                hypList.innerHTML = '';
                [
                    'A validating supervisor reduces contradictory writes more than retry logic alone.',
                    'Confidence-weighted arbitration outperforms simple majority voting when agents differ in reliability.',
                    'Contradiction rate is a useful leading indicator of downstream error.'
                ].forEach(function (h) {
                    var li = document.createElement('li');
                    li.textContent = h;
                    hypList.appendChild(li);
                });
            }
            summary.removeAttribute('hidden');
            drawCiteNet();
        }

        if (runBtn) runBtn.addEventListener('click', search);
        if (qEl) qEl.addEventListener('keydown', function (e) {
            if (e.key === 'Enter') { e.preventDefault(); search(); }
        });

        drawCiteNet();
        if (XP.reduced()) finish();
    });
})();
