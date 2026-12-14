/* Hero agentic workflow mesh.
 *
 * A six-state sequencer drives node emphasis, wire packets and the execution
 * console from one timeline so they cannot drift apart. Every log line is tied
 * to the state that produced it.
 */
(function () {
    'use strict';
    var XP = window.XP;
    if (!XP) return;

    XP.mount('mesh', function () {
        var root = XP.$('[data-mesh]');
        if (!root) return;

        var statusEl = XP.$('[data-mesh-status-text]', root);
        var statusWrap = XP.$('[data-mesh-status]', root);
        var logEl = XP.$('[data-mesh-log]', root);
        var toggleBtn = XP.$('[data-mesh-toggle]', root);
        var toggleLabel = XP.$('[data-mesh-toggle-label]', root);
        var replayBtn = XP.$('[data-mesh-replay]', root);

        var nodes = {};
        XP.$$('[data-node]', root).forEach(function (n) {
            var key = n.getAttribute('data-node');
            (nodes[key] || (nodes[key] = [])).push(n);
        });
        var packets = {};
        XP.$$('[data-packet]', root).forEach(function (p) {
            packets[p.getAttribute('data-packet')] = p;
        });

        var STATUS = {
            idle: 'Idle',
            queued: 'Queued',
            processing: 'Processing',
            validating: 'Validating',
            completed: 'Completed',
            review: 'Needs review'
        };

        /* The timeline. Each entry is one observable state. `packets` names the
         * wires that should carry a travelling pulse during that state. */
        var TIMELINE = [
            {
                state: 'idle', hold: 1100, nodes: [], packets: [],
                log: [['SYSTEM', 'Workflow initialised']]
            },
            {
                state: 'queued', hold: 1400, nodes: ['input'], packets: [],
                log: [['INPUT', 'Business request received'], ['ORCHESTRATOR', 'Decomposing task']]
            },
            {
                state: 'processing', hold: 2000, nodes: ['supervisor', 'agentA'], packets: ['in-a', 'in-s'],
                log: [['AGENT A', 'Retrieving information'], ['SUPERVISOR', 'Checking tool permissions']]
            },
            {
                state: 'processing', hold: 2000, nodes: ['agentB'], packets: ['in-b'],
                log: [['AGENT B', 'Processing structured data']]
            },
            {
                state: 'validating', hold: 1700, nodes: ['supervisor', 'agentB'], packets: ['out-a', 'out-b'],
                log: [['VALIDATION', 'Evaluating output against rules']]
            },
            {
                state: 'completed', hold: 2600, nodes: ['output'], packets: ['out-s'],
                log: [['SYSTEM', 'Workflow completed'], ['OUTPUT', 'Result written to record']]
            }
        ];

        /* Second pass shows the human-review branch, then loops to idle. */
        var REVIEW_ENTRY = {
            state: 'review', hold: 2600, nodes: ['supervisor'], packets: [],
            log: [['VALIDATION', 'Confidence below threshold'], ['SUPERVISOR', 'Human review required']]
        };

        var idx = 0;
        var pass = 0;
        var timer = null;
        var paused = false;
        var lineCount = 0;

        function stamp() {
            var d = new Date();
            return [d.getHours(), d.getMinutes(), d.getSeconds()]
                .map(function (n) { return String(n).padStart(2, '0'); })
                .join(':');
        }

        function addLog(cat, msg) {
            if (!logEl) return;
            var line = document.createElement('div');
            line.className = 'xp-console__line';
            line.setAttribute('data-cat', cat.toLowerCase());

            var t = document.createElement('span');
            t.className = 'xp-console__time';
            t.textContent = stamp();

            var c = document.createElement('span');
            c.className = 'xp-console__cat';
            c.textContent = '[' + cat + ']';

            var m = document.createElement('span');
            m.className = 'xp-console__msg';
            m.textContent = msg;

            line.appendChild(t);
            line.appendChild(c);
            line.appendChild(m);
            logEl.appendChild(line);
            lineCount++;

            while (lineCount > 40 && logEl.firstChild) {
                logEl.removeChild(logEl.firstChild);
                lineCount--;
            }
            logEl.scrollTop = logEl.scrollHeight;
        }

        function setStatus(state) {
            if (statusEl) statusEl.textContent = STATUS[state] || state;
            if (statusWrap) statusWrap.setAttribute('data-state', state);
            root.setAttribute('data-state', state);
        }

        function clearNodes() {
            Object.keys(nodes).forEach(function (k) {
                nodes[k].forEach(function (n) {
                    n.classList.remove('is-active', 'is-done', 'is-review');
                });
            });
        }

        function pulse(active) {
            Object.keys(packets).forEach(function (k) {
                var p = packets[k];
                if (!p) return;
                if (active.indexOf(k) >= 0 && !XP.reduced()) {
                    p.classList.add('is-flowing');
                } else {
                    p.classList.remove('is-flowing');
                }
            });
        }

        function apply(entry, instant) {
            clearNodes();
            entry.nodes.forEach(function (k) {
                (nodes[k] || []).forEach(function (n) {
                    n.classList.add(entry.state === 'review' ? 'is-review'
                        : entry.state === 'completed' ? 'is-done' : 'is-active');
                });
            });
            pulse(entry.packets);
            setStatus(entry.state);
            if (!instant) {
                entry.log.forEach(function (pair, i) {
                    setTimeout(function () { addLog(pair[0], pair[1]); }, i * 380);
                });
            } else {
                entry.log.forEach(function (pair) { addLog(pair[0], pair[1]); });
            }
        }

        function step() {
            if (paused) return;
            var entry = TIMELINE[idx];
            apply(entry, false);

            timer = setTimeout(function () {
                if (paused) return;
                idx++;
                if (idx >= TIMELINE.length) {
                    idx = 0;
                    pass++;
                    /* Every second pass, insert the review branch before idling. */
                    if (pass % 2 === 0) {
                        apply(REVIEW_ENTRY, false);
                        timer = setTimeout(function () {
                            if (paused) return;
                            step();
                        }, REVIEW_ENTRY.hold);
                        return;
                    }
                }
                step();
            }, entry.hold);
        }

        function stop() {
            clearTimeout(timer);
            timer = null;
        }

        function start() {
            stop();
            if (XP.reduced()) {
                /* Settle into a representative finished state, no looping. */
                clearNodes();
                ['input', 'agentA', 'supervisor', 'agentB', 'output'].forEach(function (k) {
                    (nodes[k] || []).forEach(function (n) { n.classList.add('is-done'); });
                });
                setStatus('completed');
                logEl.innerHTML = '';
                lineCount = 0;
                addLog('SYSTEM', 'Workflow initialised');
                addLog('INPUT', 'Business request received');
                addLog('ORCHESTRATOR', 'Decomposing task');
                addLog('AGENT A', 'Retrieving information');
                addLog('SUPERVISOR', 'Checking tool permissions');
                addLog('AGENT B', 'Processing structured data');
                addLog('VALIDATION', 'Evaluating output against rules');
                addLog('SYSTEM', 'Workflow completed');
                return;
            }
            idx = 0;
            step();
        }

        /* Only run while the mesh is on screen. */
        var offLoop = XP.loop(root, function (t, dt) {
            /* The timeline drives itself with timers; the loop exists only to
             * start and stop it with visibility. */
        });

        var visOff = XP.observe(root, function (on) {
            if (on) { if (!timer && !paused) start(); }
            else { stop(); }
        });

        function togglePause() {
            paused = !paused;
            if (paused) {
                stop();
                if (toggleBtn) toggleBtn.setAttribute('aria-pressed', 'true');
                if (toggleLabel) toggleLabel.textContent = 'Resume';
                setStatus('idle');
                addLog('SYSTEM', 'Simulation paused');
            } else {
                if (toggleBtn) toggleBtn.setAttribute('aria-pressed', 'false');
                if (toggleLabel) toggleLabel.textContent = 'Pause';
                addLog('SYSTEM', 'Simulation resumed');
                step();
            }
        }

        if (toggleBtn) toggleBtn.addEventListener('click', togglePause);

        if (replayBtn) {
            replayBtn.addEventListener('click', function () {
                stop();
                paused = false;
                if (toggleBtn) toggleBtn.setAttribute('aria-pressed', 'false');
                if (toggleLabel) toggleLabel.textContent = 'Pause';
                logEl.innerHTML = '';
                lineCount = 0;
                idx = 0;
                start();
            });
        }

        start();
    });
})();
