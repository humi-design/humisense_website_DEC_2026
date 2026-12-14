/* Services showcase and delivery methodology.
 *
 * Both follow the same pattern: a list of selectable rows drives a single
 * detail panel. The showcase draws a small node diagram per service so the
 * rail changes picture, not only words.
 */
(function () {
    'use strict';
    var XP = window.XP;
    if (!XP) return;

    /* Node positions per capability, in the 400x200 scene viewBox. */
    var SCENES = [
        [[40, 100], [140, 100], [240, 100], [340, 100], [240, 160]],
        [[40, 100], [120, 60], [120, 140], [230, 100], [340, 100]],
        [[40, 100], [150, 100], [270, 45], [270, 100], [270, 155], [350, 100]],
        [[40, 100], [140, 60], [140, 140], [250, 100], [350, 100]],
        [[40, 60], [40, 140], [150, 100], [260, 100], [350, 100]],
        [[40, 50], [40, 100], [40, 150], [160, 100], [270, 100], [350, 100]]
    ];

    var EDGES = [
        [[0, 1], [1, 2], [2, 3], [2, 4]],
        [[0, 1], [0, 2], [1, 3], [2, 3], [3, 4]],
        [[0, 1], [1, 2], [1, 3], [1, 4], [2, 5], [3, 5], [4, 5]],
        [[0, 1], [0, 2], [1, 3], [2, 3], [3, 4]],
        [[0, 2], [1, 2], [2, 3], [3, 4]],
        [[0, 3], [1, 3], [2, 3], [3, 4], [4, 5]]
    ];

    XP.mount('showcase', function () {
        var root = XP.$('[data-showcase]');
        if (!root) return;

        var rows = XP.$$('.xp-showcase__row', root);
        var items = XP.$$('.xp-showcase__item', root);
        var segments = XP.$$('.xp-showcase__segment', root);
        var badge = XP.$('[data-cap-badge]', root);
        var count = XP.$('[data-cap-count]', root);
        var title = XP.$('[data-cap-title]', root);
        var desc = XP.$('[data-cap-desc]', root);
        var feats = XP.$('[data-cap-feats]', root);
        var ints = XP.$('[data-cap-integrations]', root);
        var cta = XP.$('[data-cap-cta]', root);
        var sceneNodes = XP.$('.xp-scene__nodes', root);
        var rail = XP.$('.xp-showcase__rail', root);
        var svgNS = 'http://www.w3.org/2000/svg';

        function drawScene(i) {
            if (!sceneNodes) return;
            var pts = SCENES[i] || SCENES[0];
            var edges = EDGES[i] || EDGES[0];
            sceneNodes.innerHTML = '';

            edges.forEach(function (pair) {
                var a = pts[pair[0]], b = pts[pair[1]];
                if (!a || !b) return;
                var mx = (a[0] + b[0]) / 2;
                var line = document.createElementNS(svgNS, 'path');
                line.setAttribute('d', 'M' + a[0] + ' ' + a[1] +
                    ' C' + mx + ' ' + a[1] + ' ' + mx + ' ' + b[1] + ' ' + b[0] + ' ' + b[1]);
                line.setAttribute('fill', 'none');
                line.setAttribute('stroke', 'currentColor');
                line.setAttribute('stroke-opacity', '0.22');
                line.setAttribute('stroke-width', '1.2');
                sceneNodes.appendChild(line);
            });

            pts.forEach(function (p, idx) {
                var circle = document.createElementNS(svgNS, 'circle');
                circle.setAttribute('cx', p[0]);
                circle.setAttribute('cy', p[1]);
                circle.setAttribute('r', idx === 0 ? 5 : 4);
                circle.setAttribute('fill', 'currentColor');
                circle.setAttribute('fill-opacity', idx === 0 ? '0.85' : '0.35');
                sceneNodes.appendChild(circle);
            });
        }

        function fillChips(ul, csv, alt) {
            if (!ul) return;
            ul.innerHTML = '';
            (csv || '').split('|').forEach(function (t) {
                if (!t) return;
                var li = document.createElement('li');
                li.className = 'xp-chip' + (alt ? ' xp-chip--alt' : '');
                li.textContent = t;
                ul.appendChild(li);
            });
        }

        function select(i) {
            rows.forEach(function (r, idx) {
                var on = idx === i;
                r.setAttribute('aria-selected', on ? 'true' : 'false');
                r.tabIndex = on ? 0 : -1;
            });
            items.forEach(function (it, idx) { it.classList.toggle('is-active', idx === i); });
            segments.forEach(function (s, idx) { s.classList.toggle('is-on', idx <= i); });

            var row = rows[i];
            if (!row) return;

            if (badge) badge.textContent = row.getAttribute('data-src-cat');
            if (count) count.textContent = ('0' + (i + 1)).slice(-2) + ' / 06';
            if (title) title.textContent = row.getAttribute('data-src-name');
            if (desc) desc.textContent = row.getAttribute('data-src-desc');
            fillChips(feats, row.getAttribute('data-src-feats'), false);
            fillChips(ints, row.getAttribute('data-src-integrations'), true);
            if (cta) cta.setAttribute('href', row.getAttribute('data-src-url'));
            drawScene(i);

            if (rail && !XP.reduced()) {
                rail.classList.remove('is-swapping');
                void rail.offsetWidth;
                rail.classList.add('is-swapping');
            }
        }

        rows.forEach(function (row, i) {
            row.addEventListener('click', function () { select(i); });
            row.addEventListener('keydown', function (e) {
                var next = -1;
                if (e.key === 'ArrowDown' || e.key === 'ArrowRight') next = (i + 1) % rows.length;
                else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') next = (i - 1 + rows.length) % rows.length;
                else if (e.key === 'Home') next = 0;
                else if (e.key === 'End') next = rows.length - 1;
                if (next >= 0) {
                    e.preventDefault();
                    select(next);
                    rows[next].focus();
                }
            });
        });

        select(0);
    });

    /* --- Delivery methodology --------------------------------------------- */

    XP.mount('delivery', function () {
        var root = XP.$('[data-delivery]');
        if (!root) return;

        var stages = XP.$$('.xp-delivery__stage', root);

        function open(i) {
            stages.forEach(function (s, idx) {
                var on = idx === i;
                s.classList.toggle('is-active', on);
                var btn = XP.$('.xp-delivery__btn', s);
                if (btn) btn.setAttribute('aria-expanded', on ? 'true' : 'false');
            });
        }

        stages.forEach(function (stage, i) {
            var btn = XP.$('.xp-delivery__btn', stage);
            if (btn) btn.addEventListener('click', function () { open(i); });
        });

        open(0);
    });
})();
