/* ==========================================================================
   HUMISENSE — page composition behaviours
   Only what the transformed pages need. Every initialiser is a no-op when its
   markup is absent, so this file is inert on any page that does not use it.

   01. Product row selector (products landing)
   02. Workflow stepper (product + service detail)
   03. Reveal on scroll
   ========================================================================== */

(function () {
    'use strict';

    var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    /* --- 01. Product row selector ---------------------------------------
       Each row names a product; the preview beside it shows that product's
       interface. Only one preview is in the DOM at a time, so the row is the
       control and the preview is the region it updates. */

    function initProductRows(root) {
        var rows = root.querySelectorAll('[data-neno-prod-row]');
        var stage = root.querySelector('[data-neno-prod-stage]');
        if (!rows.length || !stage) return;

        function select(row) {
            rows.forEach(function (r) {
                var on = r === row;
                r.setAttribute('aria-selected', on ? 'true' : 'false');
                r.classList.toggle('neno-row--active', on);
            });

            var tpl = document.getElementById(row.getAttribute('data-neno-prod-row'));
            if (!tpl) return;

            stage.innerHTML = '';
            stage.appendChild(tpl.content.cloneNode(true));

            // The stage is a live region; announce what changed.
            var title = row.querySelector('.neno-row__title');
            if (title) stage.setAttribute('aria-label', title.textContent.trim());
        }

        rows.forEach(function (row) {
            row.addEventListener('click', function (e) {
                // Let real links inside the row work normally.
                if (e.target.closest('a')) return;
                select(row);
            });

            row.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' || e.key === ' ') {
                    if (e.target.closest('a')) return;
                    e.preventDefault();
                    select(row);
                }
            });
        });

        var current = root.querySelector('[data-neno-prod-row][aria-selected="true"]');
        if (current) select(current);
    }

    /* --- 02. Workflow stepper -------------------------------------------
       A step list where one step's detail is visible at a time. All panels
       are present in the markup, so the text survives with JavaScript off. */

    function initWorkflow(root) {
        var steps = root.querySelectorAll('[data-neno-wf-step]');
        if (!steps.length) return;

        function show(step) {
            steps.forEach(function (s) {
                var on = s === step;
                s.classList.toggle('is-active', on);
                // These are role="tab" controls, so aria-selected is the
                // attribute assistive tech reads; aria-expanded is wrong here.
                s.setAttribute('aria-selected', on ? 'true' : 'false');
                s.tabIndex = on ? 0 : -1;
                var panel = document.getElementById(s.getAttribute('aria-controls'));
                if (panel) panel.hidden = !on;
            });
        }

        steps.forEach(function (step, i) {
            step.addEventListener('click', function () { show(step); });

            step.addEventListener('keydown', function (e) {
                var next = null;
                if (e.key === 'ArrowDown' || e.key === 'ArrowRight') next = steps[i + 1];
                if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') next = steps[i - 1];
                if (e.key === 'Home') next = steps[0];
                if (e.key === 'End') next = steps[steps.length - 1];
                if (!next) return;
                e.preventDefault();
                show(next);
                next.focus();
            });
        });

        show(steps[0]);
    }

    /* --- 03. Reveal on scroll -------------------------------------------
       Opt-in via data-neno-reveal. Deliberately not applied to every element
       — only to sections that benefit from arriving as a unit. */

    function initReveal() {
        var items = document.querySelectorAll('[data-neno-reveal]');
        if (!items.length) return;

        if (reduceMotion || !('IntersectionObserver' in window)) {
            items.forEach(function (el) { el.classList.add('is-visible'); });
            return;
        }

        var io = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (!entry.isIntersecting) return;
                entry.target.classList.add('is-visible');
                io.unobserve(entry.target);
            });
        }, { rootMargin: '0px 0px -12% 0px', threshold: 0.1 });

        items.forEach(function (el) { io.observe(el); });
    }

    function init() {
        var productRoot = document.querySelector('[data-neno-products]');
        if (productRoot) initProductRows(productRoot);

        document.querySelectorAll('[data-neno-workflow]').forEach(initWorkflow);
        initReveal();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
