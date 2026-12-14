/* ==========================================================================
   intelligence — motion and interaction for the homepage visualisations

   One module drives every animated section on the homepage. It is written
   against the page rather than against a framework: each section declares
   its own behaviour with a data attribute, and this file supplies the
   behaviour.

     data-net          hero intelligence network (canvas particles)
     data-flow         multi-stage workflow: line draw + sequential activation
     data-agents       multi-agent orchestration handoffs
     data-demo         interactive solution demonstration
     data-ecosystem    business systems flowing into agents
     data-transform    before/after operations comparison

   Design rules
   ------------
   - Nothing here is decorative. Every animation carries meaning: a line
     drawing means a stage is reached, a particle means a record moving, a
     node lighting means an agent working.
   - Scroll drives state, never scroll position on a loop. Each section
     reports progress 0-1 from an IntersectionObserver-free scroll read on
     the rAF tick that is already running for the canvases, so there is no
     second scroll listener per section.
   - Every loop stops when its section leaves the viewport and when the tab
     is hidden. A page that is not being looked at does no work.
   - prefers-reduced-motion is honoured by setting the finished state
     immediately. The content is never hidden behind an animation.

   No dependencies. No framework. No build step.
   ========================================================================== */

(function () {
    'use strict';

    var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    var docEl = document.documentElement;

    function reduced() { return reduceMotion.matches; }
    function clamp01(v) { return v < 0 ? 0 : (v > 1 ? 1 : v); }
    function lerp(a, b, t) { return a + (b - a) * t; }

    /* Ease with no overshoot. Bounce reads as decoration; this reads as
       something settling into place. */
    function easeOutCubic(t) { var u = 1 - t; return 1 - u * u * u; }

    var tokens = (function () {
        var cs = getComputedStyle(docEl);
        function read(name, fallback) {
            var v = (cs.getPropertyValue(name) || '').trim();
            return v || fallback;
        }
        return {
            cyan: read('--cyan', '#12b5c9'),
            mustard: read('--mustard', '#e8b23a'),
            orange: read('--orange', '#e8722e'),
            magenta: read('--magenta', '#d63a7e'),
            blue: read('--blue', '#2f5cff'),
            violet: read('--violet', '#7b4dff'),
            ink: read('--ink', '#0d1117')
        };
    })();

    /* ------------------------------------------------------------------
       Shared rAF loop

       One ticker for the whole page. Canvases register a draw function and
       are called only while their section is on screen. This keeps the
       number of loops at one regardless of how many sections animate.
       ------------------------------------------------------------------ */

    var tickers = [];
    var rafId = null;
    var lastTime = 0;
    var running = false;

    function addTicker(fn) {
        tickers.push(fn);
        start();
    }

    function start() {
        if (running) return;
        running = true;
        lastTime = 0;
        rafId = requestAnimationFrame(tick);
    }

    function stop() {
        running = false;
        if (rafId) cancelAnimationFrame(rafId);
        rafId = null;
    }

    function tick(now) {
        rafId = requestAnimationFrame(tick);
        var dt = lastTime ? Math.min((now - lastTime) / 1000, 0.05) : 0.016;
        lastTime = now;

        if (document.hidden) return;

        for (var i = 0; i < tickers.length; i++) {
            try { tickers[i](dt, now / 1000); } catch (e) { /* one bad ticker must not kill the rest */ }
        }
    }

    document.addEventListener('visibilitychange', function () {
        if (document.hidden) {
            stop();
        } else {
            start();
        }
    });

    /* ------------------------------------------------------------------
       Visibility helper

       Tells a section when it is near the viewport so it can start and stop
       its own work. rootMargin gives a screen of lead time, which is what
       makes an animation already running by the time the user arrives.
       ------------------------------------------------------------------ */

    function whenVisible(el, onEnter, onExit, margin) {
        if (!('IntersectionObserver' in window)) {
            onEnter();
            return null;
        }
        var io = new IntersectionObserver(function (entries) {
            var e = entries[0];
            if (e.isIntersecting) onEnter(); else if (onExit) onExit();
        }, { rootMargin: margin || '120px 0px 120px 0px', threshold: 0 });
        io.observe(el);
        return io;
    }

    /* Scroll progress of an element through the viewport: 0 when its top
       reaches the bottom edge, 1 when its bottom leaves the top. */
    function progressOf(el) {
        var r = el.getBoundingClientRect();
        var vh = window.innerHeight || 1;
        var total = r.height + vh;
        if (total <= 0) return 0;
        return clamp01((vh - r.top) / total);
    }

    /* ==================================================================
       1. Hero intelligence network

       A constellation of business systems around the centre. Nodes drift
       very slightly, links form between near neighbours, and packets travel
       the links continuously. Mouse position shifts the field by a few
       pixels — enough to feel connected, not enough to distract from the
       headline.

       The canvas sits behind the hero text and is pointer-events:none.
       ================================================================== */

    function initNetwork() {
        var host = document.querySelector('[data-net]');
        if (!host) return;

        var canvas = host.querySelector('canvas');
        if (!canvas) return;
        var ctx = canvas.getContext('2d');
        if (!ctx) return;

        var narrow = window.matchMedia('(max-width: 720px)').matches;
        var COUNT = narrow ? 22 : 46;
        var LINK_DIST = narrow ? 130 : 168;
        var PACKETS = narrow ? 10 : 26;

        var w = 0, h = 0, dpr = 1;
        var nodes = [];
        var packets = [];
        var pointer = { x: 0, y: 0, tx: 0, ty: 0 };
        var active = false;
        var acc = 0;

        function size() {
            var r = host.getBoundingClientRect();
            /* The field is a soft glow, not fine detail, so 1.5x is
               indistinguishable from 2x and a third cheaper to composite. */
            dpr = Math.min(window.devicePixelRatio || 1, 1.5);
            w = Math.max(1, r.width);
            h = Math.max(1, r.height);
            canvas.width = Math.round(w * dpr);
            canvas.height = Math.round(h * dpr);
            canvas.style.width = w + 'px';
            canvas.style.height = h + 'px';
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        }

        function seed() {
            nodes = [];
            /* A loose spiral so the field has structure rather than
               uniform random scatter, which reads as noise. */
            for (var i = 0; i < COUNT; i++) {
                var t = i / COUNT;
                var ang = t * Math.PI * 5.2;
                var rad = 0.14 + t * 0.40 + (Math.random() - 0.5) * 0.10;
                nodes.push({
                    bx: 0.5 + Math.cos(ang) * rad * 1.55,
                    by: 0.5 + Math.sin(ang) * rad * 1.10,
                    x: 0, y: 0,
                    r: 1.1 + Math.random() * 1.9,
                    phase: Math.random() * Math.PI * 2,
                    speed: 0.20 + Math.random() * 0.35,
                    hue: i % 7
                });
            }
            packets = [];
            for (var p = 0; p < PACKETS; p++) packets.push(newPacket());
        }

        function newPacket() {
            var a = Math.floor(Math.random() * nodes.length);
            var b = a;
            var guard = 0;
            while (b === a && guard++ < 12) b = Math.floor(Math.random() * nodes.length);
            return { a: a, b: b, t: Math.random(), speed: 0.22 + Math.random() * 0.4 };
        }

        /* A resize reseeds the node array, so a packet can outlive the indices
           it was built from. Rebind rather than trust them. */
        function rebind(pk) {
            if (pk.a >= nodes.length || pk.b >= nodes.length || pk.a === pk.b) {
                var fresh = newPacket();
                pk.a = fresh.a; pk.b = fresh.b;
            }
            return pk;
        }

        var COLORS = [tokens.cyan, tokens.mustard, tokens.orange, tokens.magenta, tokens.violet, tokens.blue, tokens.cyan];

        function draw(dt, time) {
            if (!active) return;

            /* Ambient drift does not need 60fps, and a full-viewport canvas
               is fill-rate bound: every frame costs a whole-surface clear and
               a composite. Capping at 30fps halves that for motion no one can
               tell apart. */
            acc += dt;
            if (acc < 1 / 30) return;
            var step = acc;
            acc = 0;

            pointer.x += (pointer.tx - pointer.x) * 0.05;
            pointer.y += (pointer.ty - pointer.y) * 0.05;

            ctx.clearRect(0, 0, w, h);

            var i, n;
            for (i = 0; i < nodes.length; i++) {
                n = nodes[i];
                n.x = n.bx * w + Math.sin(time * n.speed + n.phase) * 7 + pointer.x * 12;
                n.y = n.by * h + Math.cos(time * n.speed * 0.8 + n.phase) * 6 + pointer.y * 10;
            }

            /* Links. Only near neighbours are joined, and the alpha falls off
               with distance, so the graph has a readable local structure
               rather than a uniform web.

               All links go into one path with a constant stroke and are
               stroked once. Per-link stroke() calls would cost a state change
               each and dominate the frame on a software rasteriser. */
            ctx.lineWidth = 1;
            ctx.strokeStyle = 'rgba(255,255,255,0.15)';
            ctx.beginPath();
            for (i = 0; i < nodes.length; i++) {
                for (var j = i + 1; j < nodes.length; j++) {
                    var dx = nodes[i].x - nodes[j].x;
                    var dy = nodes[i].y - nodes[j].y;
                    if (dx * dx + dy * dy > LINK_DIST * LINK_DIST) continue;
                    ctx.moveTo(nodes[i].x, nodes[i].y);
                    ctx.lineTo(nodes[j].x, nodes[j].y);
                }
            }
            ctx.stroke();

            /* Packets: a record in flight between two systems.

               Advance every packet exactly once, then draw them grouped by
               colour so the fill changes once per colour rather than once per
               packet. */
            for (i = 0; i < packets.length; i++) {
                packets[i].t += packets[i].speed * step;
                if (packets[i].t >= 1) packets[i] = newPacket();
            }

            for (var c = 0; c < COLORS.length; c++) {
                var opened = false;
                for (i = 0; i < packets.length; i++) {
                    if (i % COLORS.length !== c) continue;
                    var pk = rebind(packets[i]);
                    var A = nodes[pk.a], B = nodes[pk.b];
                    if (!A || !B) continue;
                    var e = easeOutCubic(pk.t);
                    var px = lerp(A.x, B.x, e);
                    var py = lerp(A.y, B.y, e);
                    if (!opened) {
                        ctx.beginPath();
                        opened = true;
                        ctx.fillStyle = COLORS[c];
                        ctx.globalAlpha = 0.8;
                    }
                    ctx.moveTo(px + 1.9, py);
                    ctx.arc(px, py, 1.9, 0, Math.PI * 2);
                }
                if (opened) { ctx.fill(); ctx.globalAlpha = 1; }
            }

            /* Nodes, with a soft halo on the ones currently active. Also
               batched per colour. */
            for (c = 0; c < COLORS.length; c++) {
                var any = false;
                ctx.beginPath();
                for (i = 0; i < nodes.length; i++) {
                    n = nodes[i];
                    if (n.hue % COLORS.length !== c) continue;
                    var pulse = 0.55 + 0.45 * Math.sin(time * n.speed * 2 + n.phase);
                    var rad = n.r * (0.85 + pulse * 0.4);
                    ctx.moveTo(n.x + rad, n.y);
                    ctx.arc(n.x, n.y, rad, 0, Math.PI * 2);
                    any = true;
                }
                if (!any) continue;
                ctx.fillStyle = COLORS[c];
                ctx.globalAlpha = 0.6;
                ctx.fill();
                ctx.globalAlpha = 1;
            }
        }

        size();
        seed();
        addTicker(draw);

        var resizeTimer = null;
        window.addEventListener('resize', function () {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(function () { size(); seed(); }, 180);
        }, { passive: true });

        if (window.matchMedia('(pointer: fine)').matches) {
            host.addEventListener('pointermove', function (ev) {
                var r = host.getBoundingClientRect();
                pointer.tx = ((ev.clientX - r.left) / r.width - 0.5) * 2;
                pointer.ty = ((ev.clientY - r.top) / r.height - 0.5) * 2;
            }, { passive: true });
            host.addEventListener('pointerleave', function () {
                pointer.tx = 0; pointer.ty = 0;
            }, { passive: true });
        }

        whenVisible(host, function () { active = true; }, function () { active = false; }, '200px 0px 200px 0px');

        /* Reduced motion: draw one frame and stop. The field is still there,
           it simply is not moving. */
        if (reduced()) {
            active = true;
            draw(0, 0);
            active = false;
        }
    }

    /* ==================================================================
       2. Multi-stage workflow

       A row of stages joined by a track. As the section scrolls through the
       viewport the track fills, stages activate in order, and each stage's
       detail panel becomes readable. Hover or keyboard focus on a stage
       shows its explanation immediately.

       The stage list is authored in the template; this only drives state.
       ================================================================== */

    function initFlow() {
        var root = document.querySelector('[data-flow]');
        if (!root) return;

        var stages = Array.prototype.slice.call(root.querySelectorAll('[data-flow-stage]'));
        if (!stages.length) return;

        var track = root.querySelector('[data-flow-track]');
        var progressEl = root.querySelector('[data-flow-progress]');
        var count = stages.length;
        var activated = 0;
        var manual = -1;

        function setActive(n) {
            for (var i = 0; i < count; i++) {
                stages[i].classList.toggle('is-on', i < n);
                stages[i].classList.toggle('is-current', i === n - 1);
                stages[i].setAttribute('aria-current', i === n - 1 ? 'step' : 'false');
            }
            if (progressEl) progressEl.textContent = String(Math.max(0, n)).padStart(2, '0');
        }

        function update() {
            var p = progressOf(root);
            /* Map the middle 70% of the section's travel to the full stage
               run, so the stages finish while the section is comfortably in
               view rather than as it is leaving. */
            var t = clamp01((p - 0.14) / 0.62);
            var n = Math.round(t * count);

            if (manual >= 0) {
                setActive(manual + 1);
                if (track) track.style.setProperty('--flow-fill', ((manual + 1) / count * 100) + '%');
                return;
            }

            if (n !== activated) {
                activated = n;
                setActive(n);
            }
            if (track) track.style.setProperty('--flow-fill', (t * 100) + '%');
        }

        /* Hover / focus override: the user is asking about a specific stage,
           so stop the scroll driver from fighting them. */
        stages.forEach(function (st, i) {
            function on() { manual = i; update(); st.classList.add('is-focus'); }
            function off() { manual = -1; st.classList.remove('is-focus'); update(); }
            st.addEventListener('pointerenter', on);
            st.addEventListener('pointerleave', off);
            st.addEventListener('focusin', on);
            st.addEventListener('focusout', off);
        });

        if (reduced()) {
            setActive(count);
            if (track) track.style.setProperty('--flow-fill', '100%');
            return;
        }

        setActive(0);

        /* progressOf() reads layout, so the scroll driver only ticks while
           the section is on screen. A page that is not being looked at does
           no layout work at all. */
        var onScreen = false;
        whenVisible(root, function () { onScreen = true; }, function () { onScreen = false; });
        addTicker(function () { if (onScreen) update(); });
    }

    /* ==================================================================
       3. Multi-agent orchestration

       Agents arranged around a task. A request moves between them in the
       order the copy describes, lighting each one as it works and leaving a
       short trail. The narrative is carried by the caption line, which
       always names what is happening right now.

       This is a labelled illustration of a handoff sequence, not a claim
       that a live system is running on the page.
       ================================================================== */

    function initAgents() {
        var root = document.querySelector('[data-agents]');
        if (!root) return;

        var agents = Array.prototype.slice.call(root.querySelectorAll('[data-agent]'));
        if (!agents.length) return;

        var caption = root.querySelector('[data-agent-caption]');
        var stageEl = root.querySelector('[data-agent-stage]');
        var packet = root.querySelector('[data-agent-packet]');
        var n = agents.length;
        var idx = 0;
        var acc = 0;
        var HOLD = 1.5;

        var names = agents.map(function (a) { return a.getAttribute('data-agent') || ''; });
        var notes = agents.map(function (a) { return a.getAttribute('data-agent-note') || ''; });

        function activate(i) {
            agents.forEach(function (a, k) {
                a.classList.toggle('is-active', k === i);
                a.classList.toggle('is-done', k < i);
            });
            if (caption) caption.textContent = notes[i] || '';
            if (stageEl) stageEl.textContent = names[i] || '';
            if (packet) {
                var target = agents[i];
                var rb = root.getBoundingClientRect();
                var ab = target.getBoundingClientRect();
                packet.style.setProperty('--px', (ab.left - rb.left + ab.width / 2) + 'px');
                packet.style.setProperty('--py', (ab.top - rb.top + ab.height / 2) + 'px');
                packet.classList.remove('is-moving');
                void packet.offsetWidth;
                packet.classList.add('is-moving');
            }
        }

        if (reduced()) {
            agents.forEach(function (a) { a.classList.add('is-done'); });
            if (caption) caption.textContent = notes[n - 1] || '';
            return;
        }

        activate(0);
        addTicker(function (dt) {
            acc += dt;
            if (acc < HOLD) return;
            acc = 0;
            idx = (idx + 1) % n;
            activate(idx);
        });
    }

    /* ==================================================================
       4. Interactive solution demonstrations

       Each demo is a short ordered run of steps with a moving record. The
       record advances on a timer while the demo is on screen, and the
       step list highlights as it passes. Buttons let a visitor step through
       it themselves.

       Every demo is labelled as a simulation in the markup. Nothing here
       touches a network or claims to be a live integration.
       ================================================================== */

    function initDemo(root) {
        var steps = Array.prototype.slice.call(root.querySelectorAll('[data-demo-step]'));
        if (!steps.length) return;

        var record = root.querySelector('[data-demo-record]');
        var fill = root.querySelector('[data-demo-fill]');
        var idx = 0;
        var acc = 0;
        var HOLD = 1.35;
        var active = false;
        var paused = false;

        function paint(i, done) {
            steps.forEach(function (s, k) {
                s.classList.toggle('is-on', k < i || done);
                s.classList.toggle('is-current', !done && k === i);
            });
            if (record) {
                record.textContent = steps[i] ? (steps[i].getAttribute('data-label') || '') : '';
            }
            if (fill) fill.style.setProperty('--demo-fill', ((i + (done ? 1 : 0)) / steps.length * 100) + '%');
        }

        function advance() {
            idx = (idx + 1) % (steps.length + 1);
            paint(Math.min(idx, steps.length - 1), idx >= steps.length);
        }

        root.querySelectorAll('[data-demo-next]').forEach(function (btn) {
            btn.addEventListener('click', function () { paused = true; advance(); });
        });
        root.querySelectorAll('[data-demo-reset]').forEach(function (btn) {
            btn.addEventListener('click', function () { paused = false; idx = 0; acc = 0; paint(0, false); });
        });

        paint(0, false);

        if (reduced()) {
            steps.forEach(function (s) { s.classList.add('is-on'); });
            if (fill) fill.style.setProperty('--demo-fill', '100%');
            return;
        }

        whenVisible(root, function () { active = true; }, function () { active = false; });

        addTicker(function (dt) {
            if (!active || paused) return;
            acc += dt;
            if (acc < HOLD) return;
            acc = 0;
            advance();
        });
    }

    function initDemos() {
        var roots = document.querySelectorAll('[data-demo]');
        Array.prototype.forEach.call(roots, initDemo);
    }

    /* ==================================================================
       5. Technology ecosystem

       Systems around a centre. Each system sends a record toward the agents
       and receives one back. The motion is the point: it shows two-way
       traffic rather than a static diagram.

       Uses SVG paths authored in the template so the curves are hand-tuned
       rather than generated.
       ================================================================== */

    function initEcosystem() {
        var root = document.querySelector('[data-ecosystem]');
        if (!root) return;

        var links = Array.prototype.slice.call(root.querySelectorAll('[data-eco-link]'));
        if (!links.length) return;

        var dots = [];
        links.forEach(function (link) {
            var path = link.querySelector('path');
            if (!path) return;
            var len = 0;
            try { len = path.getTotalLength(); } catch (e) { len = 0; }
            if (!len) return;
            path.style.strokeDasharray = len;
            path.style.strokeDashoffset = len;

            var dot = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
            dot.setAttribute('r', '2.6');
            dot.setAttribute('class', 'eco__dot');
            dot.style.fill = link.getAttribute('data-eco-color') || tokens.cyan;
            dot.style.opacity = '0';
            link.appendChild(dot);

            dots.push({
                path: path, dot: dot, len: len,
                t: Math.random(), speed: 0.10 + Math.random() * 0.14,
                dir: link.getAttribute('data-eco-dir') === 'in' ? -1 : 1
            });
        });

        var active = false;
        whenVisible(root, function () { active = true; }, function () { active = false; });

        if (reduced()) {
            links.forEach(function (l) { l.classList.add('is-live'); });
            return;
        }

        addTicker(function (dt, time) {
            if (!active) return;
            for (var i = 0; i < dots.length; i++) {
                var d = dots[i];
                d.t += d.speed * dt;
                if (d.t > 1) d.t -= 1;
                var p = d.dir > 0 ? d.t : 1 - d.t;
                var pt;
                try { pt = d.path.getPointAtLength(p * d.len); } catch (e) { continue; }
                d.dot.setAttribute('cx', pt.x);
                d.dot.setAttribute('cy', pt.y);
                /* Fade at both ends so a record appears to leave one system
                   and arrive at the other rather than popping. */
                d.dot.style.opacity = String(Math.sin(d.t * Math.PI) * 0.9);
            }
        });

        /* The link strokes draw themselves once on entry. */
        if ('IntersectionObserver' in window) {
            var io = new IntersectionObserver(function (entries) {
                if (!entries[0].isIntersecting) return;
                links.forEach(function (l, i) {
                    var path = l.querySelector('path');
                    if (!path) return;
                    setTimeout(function () {
                        path.style.transition = 'stroke-dashoffset 1.1s cubic-bezier(0.22,1,0.36,1)';
                        path.style.strokeDashoffset = '0';
                        l.classList.add('is-live');
                    }, i * 90);
                });
                io.disconnect();
            }, { threshold: 0.2 });
            io.observe(root);
        } else {
            links.forEach(function (l) {
                var path = l.querySelector('path');
                if (path) path.style.strokeDashoffset = '0';
                l.classList.add('is-live');
            });
        }
    }

    /* ==================================================================
       6. Before / after transformation

       Two states of the same operation. A control swaps them; the change is
       a cross-fade of the two columns plus a marker travelling from the
       manual side to the automated side. The comparison is the content, so
       both sides stay in the DOM and readable at all times for assistive
       technology and for visitors without JavaScript.
       ================================================================== */

    function initTransform() {
        var root = document.querySelector('[data-transform]');
        if (!root) return;

        var toggle = root.querySelector('[data-transform-toggle]');
        var before = root.querySelector('[data-transform-before]');
        var after = root.querySelector('[data-transform-after]');
        if (!before || !after) return;

        function show(which) {
            root.setAttribute('data-transform-state', which);
            before.setAttribute('aria-hidden', which === 'after' ? 'true' : 'false');
            after.setAttribute('aria-hidden', which === 'before' ? 'true' : 'false');
            if (toggle) toggle.setAttribute('aria-pressed', which === 'after' ? 'true' : 'false');
        }

        if (toggle) {
            toggle.addEventListener('click', function () {
                var cur = root.getAttribute('data-transform-state') || 'before';
                show(cur === 'before' ? 'after' : 'before');
            });
        }

        /* Reveal the automated side once the section is properly in view, so
           the visitor sees the contrast without having to press anything. */
        if (!reduced() && 'IntersectionObserver' in window) {
            var io = new IntersectionObserver(function (entries) {
                if (!entries[0].isIntersecting) return;
                setTimeout(function () { show('after'); }, 700);
                io.disconnect();
            }, { threshold: 0.45 });
            io.observe(root);
        }

        show(reduced() ? 'after' : 'before');
    }

    /* ==================================================================
       Boot
       ================================================================== */

    function boot() {
        initNetwork();
        initFlow();
        initAgents();
        initDemos();
        initEcosystem();
        initTransform();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }

    if (reduceMotion.addEventListener) {
        reduceMotion.addEventListener('change', function () {
            if (reduced()) {
                document.querySelectorAll('[data-flow]').forEach(function (el) {
                    el.querySelectorAll('[data-flow-stage]').forEach(function (s) {
                        s.classList.add('is-on');
                    });
                });
            }
        });
    }

    /* Expose the palette for templates that need to colour inline SVG. */
    window.HumiIntelligence = { tokens: tokens, reduced: reduced };
})();
