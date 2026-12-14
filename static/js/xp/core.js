/* Shared interaction core.
 *
 * One requestAnimationFrame loop for the whole page. Anything that animates
 * registers here and is only ticked while its element is on screen and the
 * tab is visible. Reduced motion is honoured by running a single frame so
 * widgets settle into their final state instead of animating into it.
 */
(function () {
    'use strict';

    var XP = window.XP || (window.XP = {});

    var mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    XP.reduced = function () { return mq.matches; };
    if (mq.addEventListener) mq.addEventListener('change', function () { XP._emit(); });

    var subs = [];
    var rafId = 0;
    var last = 0;
    var started = false;

    function frame(t) {
        rafId = 0;
        var dt = last ? Math.min(t - last, 64) : 16;
        last = t;

        var list = subs.slice();
        var alive = 0;
        for (var i = 0; i < list.length; i++) {
            var s = list[i];
            if (!s.active) continue;
            alive++;
            if (document.hidden) continue;
            try {
                s.fn(t, dt);
            } catch (err) {
                // A broken subscriber must not stall the whole page.
                s.active = false;
                if (window.console) console.error('[xp] subscriber failed', err);
            }
        }
        if (alive > 0) schedule();
        else { started = false; last = 0; }
    }

    function schedule() {
        if (rafId || document.hidden) return;
        rafId = requestAnimationFrame(frame);
    }

    /* fn(t, dt) runs while at least one subscriber is active. */
    XP.onTick = function (fn) {
        var sub = { fn: fn, active: true };
        subs.push(sub);
        if (!started) { started = true; schedule(); }
        return function off() {
            sub.active = false;
            var i = subs.indexOf(sub);
            if (i >= 0) subs.splice(i, 1);
        };
    };

    document.addEventListener('visibilitychange', function () {
        if (!document.hidden && started) { last = 0; schedule(); }
    });

    /* Fires when the set of subscribers changes, so subscribers can restart. */
    var emitters = [];
    XP._emit = function () { emitters.forEach(function (f) { f(); }); };
    XP.onReducedChange = function (fn) { emitters.push(fn); };

    /* --- Visibility ------------------------------------------------------ */

    var io = null;
    function observer() {
        if (io) return io;
        io = new IntersectionObserver(function (entries) {
            entries.forEach(function (e) {
                var cbs = e.target.__xpVis;
                if (!cbs) return;
                cbs.forEach(function (c) { c(e.isIntersecting, e); });
            });
        }, { rootMargin: '120px 0px', threshold: 0 });
        return io;
    }

    XP.observe = function (el, cb) {
        if (!el) return function () {};
        if (!el.__xpVis) {
            el.__xpVis = [];
            observer().observe(el);
        }
        el.__xpVis.push(cb);
        return function () {
            var i = el.__xpVis.indexOf(cb);
            if (i >= 0) el.__xpVis.splice(i, 1);
        };
    };

    /* Runs fn(t,dt) only while el is intersecting. Reduced motion gets one
     * frame so the widget can render its settled state. */
    XP.loop = function (el, fn) {
        if (!el) return function () {};
        var offTick = null;
        var visible = false;

        function start() {
            if (offTick || !visible) return;
            if (XP.reduced()) {
                try { fn(0, 0); } catch (e) { console.error('[xp] loop failed', e); }
                return;
            }
            offTick = XP.onTick(fn);
        }
        function stop() {
            if (offTick) { offTick(); offTick = null; }
        }
        var offVis = XP.observe(el, function (on) {
            visible = on;
            if (on) start(); else stop();
        });
        XP.onReducedChange(function () {
            stop();
            if (XP.reduced() && visible) { try { fn(0, 0); } catch (e) {} }
            else if (visible) start();
        });
        return function () { stop(); offVis(); };
    };

    XP.onVisible = function (el, cb) {
        if (!el) return;
        var done = false;
        XP.observe(el, function (on) {
            if (on && !done) { done = true; cb(); }
        });
    };

    /* --- Small helpers --------------------------------------------------- */

    XP.$ = function (sel, root) { return (root || document).querySelector(sel); };
    XP.$$ = function (sel, root) {
        return Array.prototype.slice.call((root || document).querySelectorAll(sel));
    };

    XP.mount = function (name, fn) {
        if (XP._mounted && XP._mounted[name]) return;
        (XP._mounted || (XP._mounted = {}))[name] = true;
        try { fn(); } catch (e) { console.error('[xp] mount ' + name + ' failed', e); }
    };

    /* Replaces the text of el one character at a time. Returns a cancel fn. */
    XP.type = function (el, text, speed, done) {
        if (!el) return function () {};
        if (XP.reduced()) {
            el.textContent = text;
            if (done) done();
            return function () {};
        }
        var i = 0;
        var timer = setInterval(function () {
            i++;
            el.textContent = text.slice(0, i);
            if (i >= text.length) {
                clearInterval(timer);
                if (done) done();
            }
        }, speed || 18);
        return function () { clearInterval(timer); };
    };

    /* Runs a list of [delayMs, fn] steps. Returns a handle with cancel(). */
    XP.sequence = function (steps, onDone) {
        var i = 0;
        var timer = null;
        var cancelled = false;

        function next() {
            if (cancelled) return;
            if (i >= steps.length) { if (onDone) onDone(); return; }
            var step = steps[i++];
            step[1]();
            timer = setTimeout(next, step[0]);
        }
        next();
        return {
            cancel: function () { cancelled = true; clearTimeout(timer); }
        };
    };

    XP.onReady = function (fn) {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', fn, { once: true });
        } else {
            fn();
        }
    };
})();
