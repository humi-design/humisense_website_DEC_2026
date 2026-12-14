/* =========================================================================
   Page experience controllers.

   Loaded on every page except the homepage. Each controller is gated behind a
   presence check, so a page that does not contain the markup does nothing.

   Motion rules used throughout:
   - one interval per widget, cleared when the widget leaves the viewport or the
     tab is hidden, so nothing runs in the background;
   - prefers-reduced-motion renders the finished state immediately instead of
     animating;
   - no work happens until the element is actually on screen.
   ========================================================================= */
(function () {
    'use strict';

    var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

    function prefersReduced() { return reduceMotion.matches; }

    /* Run `start` when the element scrolls into view, `stop` when it leaves.
       Falls back to starting immediately where IntersectionObserver is absent. */
    function inView(el, start, stop) {
        if (!('IntersectionObserver' in window)) { start(); return; }
        var io = new IntersectionObserver(function (entries) {
            entries.forEach(function (e) {
                if (e.isIntersecting) { start(); } else if (stop) { stop(); }
            });
        }, { rootMargin: '120px' });
        io.observe(el);
    }

    /* ---------------------------------------------------------------------
       Product explorer (Batch 1)

       A list of products on the left selects which live demo runs on the
       right. Each demo is a small simulation of the product's actual job, not
       a decorative animation: the API streams a transcript, the chat answers a
       question, the automation runs its pipeline.
       --------------------------------------------------------------------- */

    var DEMOS = {
        'voice-api': function () {
            return {
                label: 'streaming speech-to-text',
                render: function (screen) {
                    var wave = document.createElement('div');
                    wave.className = 'pg-wave';
                    for (var i = 0; i < 32; i++) {
                        var bar = document.createElement('span');
                        bar.style.height = (12 + Math.random() * 70) + '%';
                        wave.appendChild(bar);
                    }
                    var log = document.createElement('ul');
                    log.className = 'pg-log';
                    screen.appendChild(wave);
                    screen.appendChild(log);

                    var lines = [
                        ['you', 'Can you pull the latest quote for order 4471?'],
                        ['stt', 'transcript → 0.94 confidence'],
                        ['api', 'intent: quote.lookup · order_id=4471'],
                        ['tts', 'speaking response…']
                    ];
                    var i2 = 0;
                    return {
                        tick: function () {
                            if (i2 < lines.length) {
                                var li = document.createElement('li');
                                li.innerHTML = '<span class="pg-log__tag">' + lines[i2][0] +
                                               '</span><span>' + lines[i2][1] + '</span>';
                                log.appendChild(li);
                                i2++;
                            } else {
                                log.innerHTML = '';
                                i2 = 0;
                            }
                            Array.prototype.forEach.call(wave.children, function (b) {
                                b.style.height = (12 + Math.random() * 70) + '%';
                            });
                        }
                    };
                }
            };
        },
        'sentinel-chat': function () {
            return {
                label: 'grounded assistant',
                render: function (screen) {
                    var thread = document.createElement('div');
                    thread.className = 'pg-thread';
                    screen.appendChild(thread);

                    var script = [
                        ['user', 'What is our return window for industrial parts?'],
                        ['bot', 'Thirty days from delivery, and 14 for custom-finished items. Source: policy doc 4.2.'],
                        ['user', 'Does that include restocking fees?'],
                        ['bot', 'No restocking fee on standard parts. Custom finishes carry 15%. Source: policy doc 4.5.']
                    ];
                    var i2 = 0;
                    function push() {
                        if (i2 >= script.length) { thread.innerHTML = ''; i2 = 0; }
                        var m = document.createElement('div');
                        m.className = 'pg-msg pg-msg--' + (script[i2][0] === 'user' ? 'user' : 'bot');
                        m.textContent = script[i2][1];
                        thread.appendChild(m);
                        i2++;
                    }
                    return { tick: push };
                }
            };
        },
        'agent-studio': function () {
            return {
                label: 'agent builder',
                render: function (screen) {
                    var pipe = document.createElement('div');
                    pipe.className = 'pg-pipe';
                    screen.appendChild(pipe);

                    var steps = ['Read incoming RFQ', 'Match part numbers', 'Draft quotation', 'Await approval'];
                    steps.forEach(function (s) {
                        var row = document.createElement('div');
                        row.className = 'pg-pipe__row';
                        row.innerHTML = '<span class="pg-pipe__name">' + s +
                                        '</span><span class="pg-pipe__state">queued</span>';
                        pipe.appendChild(row);
                    });
                    var idx = 0;
                    return {
                        tick: function () {
                            var rows = pipe.children;
                            if (idx > 0) {
                                rows[idx - 1].className = 'pg-pipe__row is-done';
                                rows[idx - 1].querySelector('.pg-pipe__state').textContent = 'done';
                            }
                            if (idx >= rows.length) {
                                Array.prototype.forEach.call(rows, function (r) {
                                    r.className = 'pg-pipe__row';
                                    r.querySelector('.pg-pipe__state').textContent = 'queued';
                                });
                                idx = 0;
                                return;
                            }
                            rows[idx].className = 'pg-pipe__row is-running';
                            rows[idx].querySelector('.pg-pipe__state').textContent = 'running';
                            idx++;
                        }
                    };
                }
            };
        },
        'social-automation': function () {
            return {
                label: 'content pipeline',
                render: function (screen) {
                    var log = document.createElement('ul');
                    log.className = 'pg-log';
                    screen.appendChild(log);
                    var items = [
                        ['source', 'new product sheet detected'],
                        ['draft', 'caption generated · 2 variants'],
                        ['review', 'queued for human approval'],
                        ['publish', 'scheduled · 09:00 UTC']
                    ];
                    var i2 = 0;
                    return {
                        tick: function () {
                            if (i2 >= items.length) { log.innerHTML = ''; i2 = 0; }
                            var li = document.createElement('li');
                            li.innerHTML = '<span class="pg-log__tag">' + items[i2][0] +
                                           '</span><span>' + items[i2][1] + '</span>';
                            log.appendChild(li);
                            i2++;
                        }
                    };
                }
            };
        },
        'custom-agents': function () {
            return {
                label: 'tool-using agent',
                render: function (screen) {
                    var log = document.createElement('ul');
                    log.className = 'pg-log';
                    screen.appendChild(log);
                    var steps = [
                        ['plan', 'decomposed task into 3 subtasks'],
                        ['tool', 'crm.search(company="Nordwerk")'],
                        ['tool', 'docs.extract(invoice_4471.pdf)'],
                        ['answer', '3 line items reconciled · 1 flagged']
                    ];
                    var i2 = 0;
                    return {
                        tick: function () {
                            if (i2 >= steps.length) { log.innerHTML = ''; i2 = 0; }
                            var li = document.createElement('li');
                            li.innerHTML = '<span class="pg-log__tag">' + steps[i2][0] +
                                           '</span><span>' + steps[i2][1] + '</span>';
                            log.appendChild(li);
                            i2++;
                        }
                    };
                }
            };
        },
        'business-automation': function () {
            return {
                label: 'document intake',
                render: function (screen) {
                    var pipe = document.createElement('div');
                    pipe.className = 'pg-pipe';
                    screen.appendChild(pipe);
                    var docs = ['rfq_2024_118.pdf', 'supplier_quote.xlsx', 'po_draft.docx'];
                    docs.forEach(function (d) {
                        var row = document.createElement('div');
                        row.className = 'pg-pipe__row';
                        row.innerHTML = '<span class="pg-pipe__name">' + d +
                                        '</span><span class="pg-pipe__state">queued</span>';
                        pipe.appendChild(row);
                    });
                    var idx = 0;
                    return {
                        tick: function () {
                            var rows = pipe.children;
                            if (idx > 0) {
                                rows[idx - 1].className = 'pg-pipe__row is-done';
                                rows[idx - 1].querySelector('.pg-pipe__state').textContent = 'extracted';
                            }
                            if (idx >= rows.length) {
                                Array.prototype.forEach.call(rows, function (r) {
                                    r.className = 'pg-pipe__row';
                                    r.querySelector('.pg-pipe__state').textContent = 'queued';
                                });
                                idx = 0;
                                return;
                            }
                            rows[idx].className = 'pg-pipe__row is-running';
                            rows[idx].querySelector('.pg-pipe__state').textContent = 'reading';
                            idx++;
                        }
                    };
                }
            };
        }
    };

    function initProductExplorer(root) {
        var buttons = root.querySelectorAll('[data-pg-prod]');
        var stage = root.querySelector('[data-pg-stage]');
        if (!buttons.length || !stage) { return; }

        var timer = null;
        var demo = null;

        function stop() {
            if (timer) { clearInterval(timer); timer = null; }
        }

        function start() {
            stop();
            if (!demo) { return; }
            timer = setInterval(function () { demo.tick(); }, 1100);
        }

        function select(id, btn) {
            Array.prototype.forEach.call(buttons, function (b) {
                b.setAttribute('aria-selected', b === btn ? 'true' : 'false');
            });

            stop();
            stage.innerHTML = '';

            var product = root.querySelector('[data-pg-data="' + id + '"]');
            var head = document.createElement('div');
            head.className = 'pg-prod-stage__head';

            if (product) {
                var name = document.createElement('h3');
                name.className = 'pg-prod-stage__name';
                name.textContent = product.getAttribute('data-name');
                head.appendChild(name);

                var stageChip = document.createElement('span');
                var st = product.getAttribute('data-stage');
                stageChip.className = 'pg-chip ' + (st === 'live' ? 'pg-chip--live' : 'pg-chip--proto');
                stageChip.textContent = st === 'live' ? 'available'
                                      : st === 'development' ? 'in development' : 'prototype';
                head.appendChild(stageChip);
            }
            stage.appendChild(head);

            var demoWrap = document.createElement('div');
            demoWrap.className = 'pg-demo';

            var bar = document.createElement('div');
            bar.className = 'pg-demo__bar';
            bar.innerHTML = '<span class="pg-demo__dot"></span><span class="pg-demo__dot"></span>' +
                            '<span class="pg-demo__dot"></span>';
            var lab = document.createElement('span');
            lab.className = 'pg-demo__label';
            demoWrap.appendChild(bar);

            var screen = document.createElement('div');
            screen.className = 'pg-demo__screen';
            demoWrap.appendChild(screen);
            stage.appendChild(demoWrap);

            var factory = DEMOS[id];
            if (!factory) { demo = null; lab.textContent = 'preview'; return; }

            var d = factory();
            lab.textContent = d.label;
            bar.appendChild(lab);
            demo = d.render(screen);

            if (prefersReduced()) {
                /* Show a representative finished state rather than animating. */
                demo.tick(); demo.tick(); demo.tick();
                return;
            }
            start();
        }

        Array.prototype.forEach.call(buttons, function (btn) {
            btn.addEventListener('click', function () { select(btn.getAttribute('data-pg-prod'), btn); });
            btn.addEventListener('keydown', function (e) {
                if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') { return; }
                e.preventDefault();
                var list = Array.prototype.slice.call(buttons);
                var i = list.indexOf(btn);
                var next = list[(i + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length];
                next.focus();
                next.click();
            });
        });

        if (buttons[0]) { buttons[0].click(); }

        inView(root, function () { if (!prefersReduced() && demo) { start(); } }, stop);
        document.addEventListener('visibilitychange', function () {
            if (document.hidden) { stop(); } else if (!prefersReduced() && demo) { start(); }
        });
    }

    /* ---------------------------------------------------------------------
       Process stepper (Batch 2)

       The service pages describe an approach as an ordered list. This turns it
       into a navigable sequence: selecting a step shows its detail and fills
       the rail to the step's position, so progress through the method is
       visible rather than implied.
       --------------------------------------------------------------------- */

    function initStepper(root) {
        var steps = root.querySelectorAll('[data-pg-step]');
        var panels = root.querySelectorAll('[data-pg-step-panel]');
        var fill = root.querySelector('[data-pg-step-fill]');
        if (!steps.length || !panels.length) { return; }

        function select(index) {
            Array.prototype.forEach.call(steps, function (s, i) {
                s.setAttribute('aria-selected', i === index ? 'true' : 'false');
                s.tabIndex = i === index ? 0 : -1;
            });
            Array.prototype.forEach.call(panels, function (p, i) {
                p.hidden = i !== index;
            });
            if (fill) {
                fill.style.width = ((index + 1) / steps.length * 100) + '%';
            }
        }

        Array.prototype.forEach.call(steps, function (btn, i) {
            btn.addEventListener('click', function () { select(i); });
            btn.addEventListener('keydown', function (e) {
                var delta = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1
                          : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
                if (!delta) { return; }
                e.preventDefault();
                var next = (i + delta + steps.length) % steps.length;
                steps[next].focus();
                select(next);
            });
        });

        select(0);
    }

    /* ---------------------------------------------------------------------
       Capability filter (Batch 2)

       Filters a capability grid by the technology each capability depends on.
       Buttons carry aria-pressed so the active filter is exposed to assistive
       technology, and the count announces how many remain.
       --------------------------------------------------------------------- */

    function initCapFilter(root) {
        var buttons = root.querySelectorAll('[data-pg-filter]');
        var items = root.querySelectorAll('[data-pg-tags]');
        var count = root.querySelector('[data-pg-count]');
        if (!buttons.length || !items.length) { return; }

        function apply(filter) {
            var shown = 0;
            Array.prototype.forEach.call(items, function (item) {
                var tags = (item.getAttribute('data-pg-tags') || '').split('|');
                var match = filter === 'all' || tags.indexOf(filter) !== -1;
                if (match) { item.removeAttribute('hidden'); shown++; }
                else { item.setAttribute('hidden', ''); }
            });
            if (count) { count.textContent = shown + ' of ' + items.length; }
        }

        Array.prototype.forEach.call(buttons, function (btn) {
            btn.addEventListener('click', function () {
                Array.prototype.forEach.call(buttons, function (b) {
                    b.setAttribute('aria-pressed', b === btn ? 'true' : 'false');
                });
                apply(btn.getAttribute('data-pg-filter'));
            });
        });

        apply('all');
    }

    /* ---------------------------------------------------------------------
       Curriculum accordion (Batch 3)

       A course with fourteen modules and four topics each is a wall of text
       when fully expanded. This collapses it to one line per module and opens
       the first. The meter shows how much of the curriculum is open, which
       gives a sense of course size at a glance.
       --------------------------------------------------------------------- */

    function initAccordion(root) {
        var items = root.querySelectorAll('[data-pg-acc]');
        var meter = root.querySelector('[data-pg-meter-fill]');
        var meterText = root.querySelector('[data-pg-meter-text]');
        if (!items.length) { return; }

        function refresh() {
            var open = 0;
            Array.prototype.forEach.call(items, function (item) {
                var isOpen = item.getAttribute('data-open') === 'true';
                if (isOpen) { open++; }
                var btn = item.querySelector('[data-pg-acc-btn]');
                var panel = item.querySelector('[data-pg-acc-panel]');
                if (btn) { btn.setAttribute('aria-expanded', isOpen ? 'true' : 'false'); }
                if (panel) { panel.hidden = !isOpen; }
            });
            if (meter) { meter.style.width = (open / items.length * 100) + '%'; }
            if (meterText) { meterText.textContent = open + ' of ' + items.length + ' open'; }
        }

        Array.prototype.forEach.call(items, function (item) {
            var btn = item.querySelector('[data-pg-acc-btn]');
            if (!btn) { return; }
            btn.addEventListener('click', function () {
                item.setAttribute('data-open', item.getAttribute('data-open') === 'true' ? 'false' : 'true');
                refresh();
            });
        });

        refresh();
    }

    /* ---------------------------------------------------------------------
       Article contents (Batch 4)

       Marks the section the reader is currently in. Uses one observer over the
       headings rather than a scroll handler, so there is no work on every
       scroll frame.
       --------------------------------------------------------------------- */

    function initToc(root) {
        var links = root.querySelectorAll('[data-pg-toc-link]');
        if (!links.length || !('IntersectionObserver' in window)) { return; }

        var byIndex = {};
        Array.prototype.forEach.call(links, function (a) {
            byIndex[a.getAttribute('data-pg-toc-link')] = a;
        });

        var headings = [];
        Object.keys(byIndex).forEach(function (i) {
            var h = document.getElementById('section-' + i);
            if (h) { headings.push(h); }
        });
        if (!headings.length) { return; }

        function setCurrent(id) {
            Array.prototype.forEach.call(links, function (a) {
                a.classList.toggle('is-current', a.getAttribute('data-pg-toc-link') === id);
            });
        }

        var visible = {};
        var io = new IntersectionObserver(function (entries) {
            entries.forEach(function (e) {
                visible[e.target.id] = e.isIntersecting;
            });
            /* The current section is the first heading still on screen. */
            for (var i = 0; i < headings.length; i++) {
                if (visible[headings[i].id]) {
                    setCurrent(headings[i].id.replace('section-', ''));
                    return;
                }
            }
        }, { rootMargin: '-10% 0px -70% 0px' });

        headings.forEach(function (h) { io.observe(h); });
    }

    /* ---------------------------------------------------------------------
       FAQ search (Batch 5)

       Filters question and answer text as the reader types, hiding a group
       once none of its questions match. Matching is done on lowercased text
       only, so it works regardless of case and does not need a dependency.
       --------------------------------------------------------------------- */

    function initFaqSearch(root) {
        var input = root.querySelector('[data-pg-faq-input]');
        var groups = root.querySelectorAll('[data-pg-faq-group]');
        var empty = root.querySelector('[data-pg-faq-empty]');
        var clear = root.querySelector('[data-pg-faq-clear]');
        var count = root.querySelector('[data-pg-faq-count]');
        if (!input || !groups.length) { return; }

        var items = [];
        Array.prototype.forEach.call(groups, function (group) {
            Array.prototype.forEach.call(group.querySelectorAll('[data-pg-faq-item]'), function (item) {
                items.push({
                    el: item,
                    group: group,
                    text: (item.textContent || '').toLowerCase().replace(/\s+/g, ' ')
                });
            });
        });

        function apply() {
            var q = input.value.trim().toLowerCase().replace(/\s+/g, ' ');
            var shown = 0;

            items.forEach(function (it) {
                var match = !q || it.text.indexOf(q) !== -1;
                it.el.hidden = !match;
                if (match) { shown++; }
            });

            /* A group is hidden when every question inside it is hidden. */
            Array.prototype.forEach.call(groups, function (group) {
                var any = Array.prototype.some.call(
                    group.querySelectorAll('[data-pg-faq-item]'),
                    function (el) { return !el.hidden; }
                );
                group.hidden = !any;
            });

            if (empty) { empty.classList.toggle('is-visible', shown === 0); }
            if (count) { count.textContent = q ? shown + ' of ' + items.length : ''; }
            if (clear) { clear.hidden = !q; }
        }

        input.addEventListener('input', apply);
        if (clear) {
            clear.addEventListener('click', function () {
                input.value = '';
                apply();
                input.focus();
            });
        }
        input.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') { input.value = ''; apply(); }
        });

        apply();
    }

    /* --------------------------------------------------------------------- */

    function boot() {
        var explorer = document.querySelector('[data-pg-explorer]');
        if (explorer) { initProductExplorer(explorer); }

        Array.prototype.forEach.call(document.querySelectorAll('[data-pg-stepper]'), initStepper);
        Array.prototype.forEach.call(document.querySelectorAll('[data-pg-caps]'), initCapFilter);
        Array.prototype.forEach.call(document.querySelectorAll('[data-pg-accordion]'), initAccordion);
        Array.prototype.forEach.call(document.querySelectorAll('[data-pg-toc]'), initToc);
        Array.prototype.forEach.call(document.querySelectorAll('[data-pg-faq-search]'), initFaqSearch);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
