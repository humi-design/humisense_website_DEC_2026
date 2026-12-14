/* Solution blueprints, agent ecosystem and industry explorer.
 *
 * All three are the same interaction shape — a selectable list driving one
 * panel — but each renders a different body, so they are kept separate rather
 * than forced through one generic renderer.
 */
(function () {
    'use strict';
    var XP = window.XP;
    if (!XP) return;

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

    /* --- Blueprints ------------------------------------------------------- */

    XP.mount('blueprints', function () {
        var root = XP.$('[data-blueprints]');
        if (!root) return;

        var btns = XP.$$('.xp-blueprints__btn', root);
        var kicker = XP.$('[data-bp-kicker]', root);
        var title = XP.$('[data-bp-title]', root);
        var problem = XP.$('[data-bp-problem]', root);
        var chain = XP.$('[data-bp-chain]', root);
        var output = XP.$('[data-bp-output]', root);
        var systems = XP.$('[data-bp-systems]', root);
        var approvals = XP.$('[data-bp-approvals]', root);
        var panel = XP.$('.xp-blueprints__panel', root);

        function render(b) {
            if (kicker) kicker.textContent = b.getAttribute('data-src-kicker');
            if (title) title.textContent = b.getAttribute('data-src-name');
            if (problem) problem.textContent = b.getAttribute('data-src-problem');
            if (output) output.textContent = b.getAttribute('data-src-output');
            fillChips(systems, b.getAttribute('data-src-systems'), true);

            if (chain) {
                chain.innerHTML = '';
                (b.getAttribute('data-src-comps') || '').split('|').forEach(function (c, i) {
                    if (!c) return;
                    var el = document.createElement('span');
                    el.className = 'xp-blueprints__node';
                    el.textContent = c;
                    if (!XP.reduced()) el.style.animationDelay = (i * 45) + 'ms';
                    chain.appendChild(el);
                });
            }

            if (approvals) {
                approvals.innerHTML = '';
                (b.getAttribute('data-src-approvals') || '').split('|').forEach(function (a) {
                    if (!a) return;
                    var li = document.createElement('li');
                    li.textContent = a;
                    approvals.appendChild(li);
                });
            }

            if (panel && !XP.reduced()) {
                panel.classList.remove('is-swapping');
                void panel.offsetWidth;
                panel.classList.add('is-swapping');
            }
        }

        btns.forEach(function (btn, i) {
            btn.addEventListener('click', function () {
                btns.forEach(function (b, idx) {
                    var on = idx === i;
                    b.classList.toggle('is-active', on);
                    b.setAttribute('aria-selected', on ? 'true' : 'false');
                    b.tabIndex = on ? 0 : -1;
                });
                render(btn);
            });
            btn.addEventListener('keydown', function (e) {
                var next = -1;
                if (e.key === 'ArrowDown' || e.key === 'ArrowRight') next = (i + 1) % btns.length;
                else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') next = (i - 1 + btns.length) % btns.length;
                if (next >= 0) { e.preventDefault(); btns[next].click(); btns[next].focus(); }
            });
        });

        if (btns[0]) render(btns[0]);
    });

    /* --- Agents ----------------------------------------------------------- */

    XP.mount('agents', function () {
        var root = XP.$('[data-xp-agents]');
        if (!root) return;

        var btns = XP.$$('.xp-agents__btn', root);
        var kicker = XP.$('[data-xa-kicker]', root);
        var title = XP.$('[data-xa-title]', root);
        var desc = XP.$('[data-xa-desc]', root);
        var tools = XP.$('[data-xa-tools]', root);
        var permval = XP.$('[data-xa-permval]', root);

        function render(b) {
            if (kicker) kicker.textContent = b.getAttribute('data-src-kicker');
            if (title) title.textContent = b.getAttribute('data-src-name');
            if (desc) desc.textContent = b.getAttribute('data-src-desc');
            if (permval) permval.textContent = b.getAttribute('data-src-perm');
            fillChips(tools, b.getAttribute('data-src-tools'), false);
        }

        btns.forEach(function (btn, i) {
            btn.addEventListener('click', function () {
                btns.forEach(function (b, idx) {
                    var on = idx === i;
                    b.classList.toggle('is-active', on);
                    b.setAttribute('aria-selected', on ? 'true' : 'false');
                });
                render(btn);
            });
        });

        if (btns[0]) render(btns[0]);

        /* Collaboration handoff animation. */
        var collab = XP.$('[data-xa-collab]');
        var playBtn = XP.$('[data-xa-collab-play]');
        if (!collab) return;

        var steps = XP.$$('.xp-agents__step', collab);

        function resetSteps() {
            steps.forEach(function (s) { s.classList.remove('is-lit', 'is-current'); });
        }

        function play() {
            resetSteps();
            if (XP.reduced()) {
                steps.forEach(function (s) { s.classList.add('is-lit'); });
                return;
            }
            steps.forEach(function (s, i) {
                setTimeout(function () {
                    steps.forEach(function (x, idx) {
                        if (idx < i) { x.classList.remove('is-current'); x.classList.add('is-lit'); }
                    });
                    s.classList.add('is-current');
                    if (i === steps.length - 1) {
                        setTimeout(function () {
                            s.classList.remove('is-current');
                            s.classList.add('is-lit');
                        }, 900);
                    }
                }, i * 620);
            });
        }

        if (playBtn) playBtn.addEventListener('click', play);

        /* Play once when the section scrolls into view. */
        var played = false;
        XP.onVisible(collab, function () {
            if (!played) { played = true; play(); }
        });
    });

    /* --- Industries ------------------------------------------------------- */

    var INDUSTRIES = {
        manufacturing: {
            challenge: 'Production data lives on paper and in spreadsheets, so purchasing, quality and planning each keep their own version of the truth, and reconciling them takes days.',
            apps: ['Purchase order processing', 'Supplier communication', 'Quality documentation', 'RFQ management', 'Operational reporting'],
            flow: ['Request or order arrives', 'Documents parsed into structure', 'Matched against supplier and stock data', 'Exceptions routed to a planner', 'Record written to ERP'],
            systems: ['ERP', 'Email', 'PDF documents', 'Spreadsheets'],
            outcome: 'The planner spends time on exceptions instead of transcription, and the record in the ERP matches what was actually received.',
            link: '/industries/manufacturing'
        },
        distribution: {
            challenge: 'Customer RFQs arrive in every format, and pricing each one means checking several supplier lists by hand before a quote can go out.',
            apps: ['Customer RFQ processing', 'Multi-supplier quote comparison', 'Automated quote preparation', 'Specification matching', 'Sales follow-up'],
            flow: ['RFQ received by email or portal', 'Line items extracted', 'Product and specification matched', 'Supplier prices compared', 'Draft quote for review'],
            systems: ['ERP', 'Supplier portals', 'Pricing sheets', 'CRM'],
            outcome: 'Quotes go out faster and consistently, and the comparison behind each price is auditable.',
            link: '/industries/industrial-distribution'
        },
        wholesale: {
            challenge: 'Enquiries arrive faster than the team can qualify them, so good leads wait in a shared inbox and some are never answered.',
            apps: ['Lead qualification', 'Enquiry routing', 'Quote management', 'Order administration', 'Customer communication'],
            flow: ['Enquiry received', 'Classified and enriched', 'Scored against fit criteria', 'Assigned to the right rep', 'Draft response prepared'],
            systems: ['CRM', 'Email', 'Order system'],
            outcome: 'Every enquiry gets a consistent first response, and reps start with context rather than a blank record.',
            link: '/industries/b2b-businesses'
        },
        services: {
            challenge: 'Client work is documented across email, documents and a project tool, so finding what was agreed takes longer than doing the work.',
            apps: ['Document processing', 'Client communication', 'Proposal drafting', 'Time and billing support', 'Knowledge retrieval'],
            flow: ['Client request arrives', 'Context retrieved from past work', 'Draft prepared from templates', 'Reviewed by the lead', 'Filed to the client record'],
            systems: ['Email', 'Document store', 'Project tool', 'Billing system'],
            outcome: 'Institutional knowledge becomes searchable, and proposals start from precedent instead of a blank page.',
            link: '/industries/professional-services'
        },
        sme: {
            challenge: 'A small team handles sales, delivery and admin at once, so any repetitive task competes directly with billable work.',
            apps: ['Enquiry handling', 'Invoice and document processing', 'Reporting', 'Customer follow-up'],
            flow: ['Task arrives', 'Routine parts automated', 'Anything unusual flagged', 'Owner reviews the short list'],
            systems: ['Email', 'Accounting software', 'Spreadsheets'],
            outcome: 'The team spends its hours on work that needs judgement, and routine admin stops accumulating.',
            link: '/industries/small-businesses'
        },
        enterprise: {
            challenge: 'Several departments each built their own process, so data is duplicated, definitions differ, and reporting needs manual reconciliation.',
            apps: ['Cross-system document processing', 'Workflow standardisation', 'Reporting automation', 'Integration layer'],
            flow: ['Event raised in one system', 'Normalised into a shared schema', 'Processed against common rules', 'Approved at the right level', 'Written back to all systems'],
            systems: ['ERP', 'CRM', 'Data warehouse', 'Document management'],
            outcome: 'One definition of a record, and reporting that does not need a reconciliation pass before it can be trusted.',
            link: '/industries'
        }
    };

    XP.mount('industries', function () {
        var root = XP.$('[data-industries]');
        var chipWrap = XP.$('.xp-industries__chips');
        if (!root || !chipWrap) return;

        var chips = XP.$$('.xp-industries__chip', chipWrap);
        var challenge = XP.$('[data-ind-challenge]', root);
        var apps = XP.$('[data-ind-apps]', root);
        var flow = XP.$('[data-ind-flow]', root);
        var systems = XP.$('[data-ind-systems]', root);
        var outcome = XP.$('[data-ind-outcome]', root);
        var link = XP.$('[data-ind-link]', root);

        function render(key) {
            var d = INDUSTRIES[key];
            if (!d) return;

            if (challenge) challenge.textContent = d.challenge;
            if (outcome) outcome.textContent = d.outcome;
            if (link) link.setAttribute('href', d.link);

            if (apps) {
                apps.innerHTML = '';
                d.apps.forEach(function (a) {
                    var li = document.createElement('li');
                    li.textContent = a;
                    apps.appendChild(li);
                });
            }

            if (flow) {
                flow.innerHTML = '';
                d.flow.forEach(function (f) {
                    var li = document.createElement('li');
                    li.textContent = f;
                    flow.appendChild(li);
                });
            }

            fillChips(systems, (d.systems || []).join('|'), true);

            if (!XP.reduced()) {
                root.classList.remove('is-swapping');
                void root.offsetWidth;
                root.classList.add('is-swapping');
            }
        }

        chips.forEach(function (chip) {
            chip.addEventListener('click', function () {
                chips.forEach(function (c) {
                    var on = c === chip;
                    c.classList.toggle('is-active', on);
                    c.setAttribute('aria-selected', on ? 'true' : 'false');
                });
                render(chip.getAttribute('data-ind'));
            });
        });

        if (chips[0]) render(chips[0].getAttribute('data-ind'));
    });
})();
