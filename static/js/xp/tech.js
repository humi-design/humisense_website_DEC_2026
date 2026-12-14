/* Technology ecosystem: category filter plus a CSS marquee.
 *
 * The marquee is duplicated markup scrolled by a CSS animation, so it costs
 * nothing on the main thread and stops entirely under reduced motion.
 */
(function () {
    'use strict';
    var XP = window.XP;
    if (!XP) return;

    XP.mount('tech', function () {
        var grid = XP.$('[data-tech-grid]');
        if (!grid) return;

        var filters = XP.$$('[data-tech-filter]');
        var items = XP.$$('[data-tech-item]', grid);

        function apply(cat) {
            var shown = 0;
            items.forEach(function (item) {
                var match = cat === 'all' || item.getAttribute('data-tech-cat') === cat;
                item.classList.toggle('is-hidden', !match);
                if (match) shown++;
            });
            grid.setAttribute('data-shown', String(shown));
        }

        filters.forEach(function (f) {
            f.addEventListener('click', function () {
                filters.forEach(function (x) {
                    var on = x === f;
                    x.classList.toggle('is-active', on);
                    x.setAttribute('aria-pressed', on ? 'true' : 'false');
                });
                apply(f.getAttribute('data-tech-filter'));
            });
        });

        apply('all');
    });
})();
