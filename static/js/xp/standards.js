/* Quick assessment.
 *
 * Maps selected challenges to a recommended starting point and the real
 * service pages that address it. Everything happens in the browser; nothing
 * is submitted, stored or sent anywhere.
 */
(function () {
    'use strict';
    var XP = window.XP;
    if (!XP) return;

    /* Each challenge contributes a weight to one or more recommendations. */
    var CHALLENGES = {
        rfq: {
            label: 'Quote requests take too long',
            rec: 'rfq',
            services: [['RFQ automation', '/rfq-automation'], ['Quotation automation', '/quotation-automation'], ['Document automation', '/document-automation']]
        },
        docs: {
            label: 'Documents are re-keyed by hand',
            rec: 'docs',
            services: [['Document automation', '/document-automation'], ['Workflow automation', '/ai-workflow-automation'], ['Business process automation', '/business-process-automation']]
        },
        sales: {
            label: 'Enquiries go cold before we reply',
            rec: 'sales',
            services: [['Sales automation', '/sales-automation'], ['Lead generation automation', '/lead-generation-automation'], ['AI agents', '/ai-agents']]
        },
        report: {
            label: 'Reporting is manual and out of date',
            rec: 'data',
            services: [['AI consulting', '/ai-consulting'], ['Business process automation', '/business-process-automation']]
        },
        support: {
            label: 'Support answers are inconsistent',
            rec: 'agents',
            services: [['AI agents', '/ai-agents'], ['Workflow automation', '/ai-workflow-automation']]
        },
        data: {
            label: 'We cannot use the data we already have',
            rec: 'data',
            services: [['AI consulting', '/ai-consulting'], ['AI automation', '/ai-automation']]
        }
    };

    var RECOMMENDATIONS = {
        rfq: {
            title: 'Start with RFQ and quotation automation',
            why: 'This is the highest-value place to begin when quote turnaround is the bottleneck: the input is well defined, the output is checkable, and a person can stay on approval while the repetitive work is removed.'
        },
        docs: {
            title: 'Start with document processing',
            why: 'When documents are re-keyed by hand, extraction with confidence scoring usually pays back fastest, because every downstream process depends on that data being correct.'
        },
        sales: {
            title: 'Start with enquiry handling',
            why: 'When enquiries go cold, the first win is a consistent, immediate first response with the record created automatically. Qualification and routing can follow once the intake is reliable.'
        },
        agents: {
            title: 'Start with an agent plus retrieval',
            why: 'Inconsistent support answers usually come from people searching different sources. An agent grounded in one indexed knowledge base gives consistent, citable answers.'
        },
        data: {
            title: 'Start with an assessment',
            why: 'When the data itself is the obstacle, the right first step is not a build. A short assessment establishes what is usable, what needs cleaning, and which use case is realistic first.'
        }
    };

    XP.mount('assessment', function () {
        var root = XP.$('[data-assess]');
        if (!root) return;

        var chips = XP.$$('.xp-assess__chip', root);
        var empty = XP.$('[data-assess-empty]', root);
        var output = XP.$('[data-assess-output]', root);
        var title = XP.$('[data-assess-title]', root);
        var why = XP.$('[data-assess-why]', root);
        var services = XP.$('[data-assess-services]', root);

        var selected = {};

        function recompute() {
            var keys = Object.keys(selected).filter(function (k) { return selected[k]; });

            if (!keys.length) {
                if (empty) empty.hidden = false;
                if (output) output.hidden = true;
                return;
            }

            /* Tally votes, first selection wins a tie so the result is stable. */
            var tally = {};
            var order = [];
            keys.forEach(function (k) {
                var rec = CHALLENGES[k].rec;
                if (!tally[rec]) { tally[rec] = 0; order.push(rec); }
                tally[rec]++;
            });

            var best = order[0];
            order.forEach(function (r) { if (tally[r] > tally[best]) best = r; });

            var rec = RECOMMENDATIONS[best];
            if (title) title.textContent = rec.title;
            if (why) why.textContent = rec.why;

            /* Union of services across every selected challenge, deduplicated. */
            var seen = {};
            var list = [];
            keys.forEach(function (k) {
                CHALLENGES[k].services.forEach(function (pair) {
                    if (seen[pair[1]]) return;
                    seen[pair[1]] = true;
                    list.push(pair);
                });
            });

            if (services) {
                services.innerHTML = '';
                list.forEach(function (pair) {
                    var li = document.createElement('li');
                    var a = document.createElement('a');
                    a.href = pair[1];
                    a.className = 'xp-assess__link';
                    a.textContent = pair[0];
                    var arrow = document.createElement('span');
                    arrow.setAttribute('aria-hidden', 'true');
                    arrow.textContent = '→';
                    li.appendChild(a);
                    li.appendChild(arrow);
                    services.appendChild(li);
                });
            }

            if (empty) empty.hidden = true;
            if (output) output.hidden = false;
        }

        chips.forEach(function (chip) {
            chip.addEventListener('click', function () {
                var key = chip.getAttribute('data-challenge');
                selected[key] = !selected[key];
                chip.setAttribute('aria-pressed', selected[key] ? 'true' : 'false');
                chip.classList.toggle('is-on', !!selected[key]);
                recompute();
            });
        });
    });
})();
