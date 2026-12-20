/* Projections (WI-050 mock-up, round 2): the page runtime, shared by both themes.
   Tooltips, freshness banner, "changed since your last visit", issue filters, section spy,
   term-to-figure highlight, and the flow player (stepper). No library, no URL loaded. The theme switch is assets/theme.js. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var body = document.body;

  /* ---- tooltip: data-tip (HTML built from the page's own data) or data-basis (text) */
  var tip = $('#tip');
  function showTip(e, el) {
    if (!tip) return;
    if (el.dataset.tip) tip.innerHTML = el.dataset.tip;
    else { tip.textContent = ''; var b = document.createElement('div'); b.className = 'mono'; b.textContent = 'basis: ' + el.dataset.basis.replace(/&lt;/g, '<').replace(/&gt;/g, '>'); tip.appendChild(b); }
    tip.hidden = false;
    moveTip(e);
  }
  function moveTip(e) {
    if (!tip || tip.hidden) return;
    var w = tip.offsetWidth, h = tip.offsetHeight, x = e.clientX + 14, y = e.clientY + 16;
    if (x + w > window.innerWidth - 8) x = e.clientX - w - 14;
    if (y + h > window.innerHeight - 8) y = e.clientY - h - 12;
    tip.style.left = Math.max(4, x) + 'px'; tip.style.top = Math.max(4, y) + 'px';
  }
  $$('[data-tip],[data-basis]').forEach(function (el) {
    el.addEventListener('mouseenter', function (e) { showTip(e, el); });
    el.addEventListener('mousemove', moveTip);
    el.addEventListener('mouseleave', function () { tip.hidden = true; });
  });

  /* ---- freshness: assets/latest-rev.js (rewritten on each commit or run) names the newest revision */
  var stale = $('#stale');
  var head = window.VIEWS_HEAD;
  if (stale && ((head && head.rev && head.rev !== body.dataset.rev) || /[?&]stale\b/.test(location.search))) {
    stale.hidden = false;
    var d = $('#stale-detail');
    if (d) d.textContent = head && head.rev !== body.dataset.rev
      ? 'Built from ' + body.dataset.rev.slice(0, 7) + '; the project is now at ' + head.rev.slice(0, 7) + ' (' + (head.date || '') + ').'
      : 'Preview of the banner (?stale in the address).';
  }

  /* ---- changed since your last visit (home): cell states and counts kept in localStorage */
  if (body.classList.contains('home')) {
    var KEY = 'views:index';
    var now = {};
    $$('[data-k][data-v]').forEach(function (el) { now[el.dataset.k] = el.dataset.v; });
    var before = null;
    try { before = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { before = null; }
    var changed = [];
    if (before && before.v) {
      $$('[data-k][data-v]').forEach(function (el) {
        var k = el.dataset.k;
        if (k in before.v && before.v[k] !== el.dataset.v) { el.classList.add('changed'); changed.push(k); }
        else if (!(k in before.v)) { el.classList.add('changed'); changed.push(k); }
      });
    }
    var bar = $('#changes');
    if (changed.length && bar) {
      bar.hidden = false;
      $('#changes-text').textContent = changed.length + ' change(s) since your last visit (' + (before.when || '') + ', built from ' + (before.rev || '').slice(0, 7) + '), marked ◆.';
    }
    function save() { try { localStorage.setItem(KEY, JSON.stringify({ v: now, rev: body.dataset.rev, when: body.dataset.built })); } catch (e) { /* storage off */ } }
    if (!before) save();
    var seen = $('#changes-seen');
    if (seen) seen.addEventListener('click', function () { save(); bar.hidden = true; $$('.changed').forEach(function (el) { el.classList.remove('changed'); }); });
  }

  /* ---- issue filters and "show all" */
  var list = $('.issues .isslist');
  if (list) {
    $$('.filters button').forEach(function (b) {
      b.addEventListener('click', function () {
        $$('.filters button').forEach(function (x) { x.classList.toggle('on', x === b); });
        var f = b.dataset.f;
        $$('.iss', list).forEach(function (li) {
          var keep = f === 'all' || (f === 'rel' && li.dataset.rel === '1') || (f === 'thr' && li.dataset.thr === '1');
          li.classList.toggle('filtered', !keep);
        });
        if (f !== 'all') list.classList.add('all');
      });
    });
    var more = $('#showmore');
    if (more) more.addEventListener('click', function () {
      var all = list.classList.toggle('all');
      more.textContent = all ? 'Show fewer' : more.dataset.label || more.textContent;
    });
    if (more) more.dataset.label = more.textContent;
  }

  /* ---- long issue texts: three lines, then the full text on demand */
  $$('.moretext').forEach(function (b) {
    b.addEventListener('click', function () { var li = b.closest('.iss'); var o = li.classList.toggle('open'); b.textContent = o ? 'less' : 'full text'; });
  });

  /* ---- go to an anchor: open what hides it, flash it */
  function reveal(id) {
    if (!id) return;
    var el = document.getElementById(id);
    if (!el) return;
    if (el.classList.contains('flowpane')) { activate(el.dataset.scn, 0); }
    var p = el.parentElement;
    while (p) {
      if (p.tagName === 'DETAILS') p.open = true;
      if (p.classList && p.classList.contains('flowpane') && p.hidden) activate(p.dataset.scn, 0);
      if (p.classList && p.classList.contains('isslist')) p.classList.add('all');
      p = p.parentElement;
    }
    if (el.classList.contains('iss') && el.classList.contains('more')) el.parentElement.classList.add('all');
    if (!el.classList.contains('block') && !el.classList.contains('flowpane')) { el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); }
    if (el.tagName === 'TR') el.classList.add('flash');
  }
  window.addEventListener('hashchange', function () { reveal(decodeURIComponent(location.hash.slice(1))); });
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a) { var id = decodeURIComponent(a.getAttribute('href').slice(1)); setTimeout(function () { reveal(id); var t = document.getElementById(id); if (t) t.scrollIntoView({ block: 'start' }); }, 0); }
  });

  /* ---- section spy (module page) */
  var tabs = $$('.topbar .tb[data-sec]');
  if (tabs.length && 'IntersectionObserver' in window) {
    var secs = tabs.map(function (t) { return document.getElementById(t.dataset.sec); }).filter(Boolean);
    var io = new IntersectionObserver(function () {
      var y = 120, cur = null;
      secs.forEach(function (s) { if (s.getBoundingClientRect().top < y) cur = s.id; });
      tabs.forEach(function (t) { t.classList.toggle('on', t.dataset.sec === cur); });
    }, { rootMargin: '0px 0px -60% 0px', threshold: [0, 1] });
    secs.forEach(function (s) { io.observe(s); });
  }

  /* ---- term-to-figure: a legend item and its line in the context view light together */
  function lightRef(key, on) {
    $$('svg.ctx [data-k="' + key + '"]').forEach(function (g) { g.classList.toggle('lit', on); });
    $$('.iflegend [data-ref="' + key + '"]').forEach(function (g) { g.classList.toggle('lit', on); });
  }
  $$('.iflegend [data-ref], tr[data-ref]').forEach(function (el) {
    el.addEventListener('mouseenter', function () { lightRef(el.dataset.ref, true); });
    el.addEventListener('mouseleave', function () { lightRef(el.dataset.ref, false); });
  });
  $$('svg.ctx .ifl').forEach(function (g) {
    g.addEventListener('mouseenter', function () { lightRef(g.dataset.k, true); });
    g.addEventListener('mouseleave', function () { lightRef(g.dataset.k, false); });
  });

  /* ---- flow player */
  var dataEl = $('#flowdata');
  if (!dataEl) {
    if (location.hash) setTimeout(function () { reveal(decodeURIComponent(location.hash.slice(1))); }, 0);
    return;
  }
  var FLOW = JSON.parse(dataEl.textContent);
  var player = $('#player');
  var mini = $('.ctxmini');
  var state = { scn: null, i: 0, timer: null };
  var self = (document.querySelector('.titleblock.mod') || {}).id;

  function activate(scn, i) {
    if (!FLOW[scn]) return;
    state.scn = scn;
    $$('.tabs .tab').forEach(function (t) { var on = t.dataset.scn === scn; t.classList.toggle('on', on); t.setAttribute('aria-selected', on ? 'true' : 'false'); });
    $$('.flowpane').forEach(function (p) { p.hidden = p.dataset.scn !== scn; });
    setStep(i || 0);
  }
  function setStep(i) {
    var rows = FLOW[state.scn];
    i = Math.max(0, Math.min(rows.length - 1, i));
    state.i = i;
    var pane = $('.flowpane[data-scn="' + state.scn + '"]');
    $$('.srow', pane).forEach(function (r) { r.classList.toggle('on', +r.dataset.i === i); });
    $$('.steplist .st', pane).forEach(function (li) { li.classList.toggle('on', +li.dataset.i === i); });
    $$('.stepcard').forEach(function (c) { c.hidden = !(c.dataset.scn === state.scn && +c.dataset.i === i); });
    $('#pos').textContent = state.scn + ' · step ' + (i + 1) + ' / ' + rows.length;
    // the context view, lit by the step
    $$('[data-k]', mini).forEach(function (g) { g.classList.remove('lit'); });
    var d = rows[i];
    var away = !d.lit;
    mini.classList.toggle('away', away);
    if (d.lit) d.lit.forEach(function (k) { $$('[data-k="' + k + '"]', mini).forEach(function (g) { g.classList.add('lit'); }); });
    var et = $('.elsetext', mini);
    if (away) { $('.elsewhere', mini).classList.add('lit'); et.textContent = (d.else || []).join('  →  '); }
    else et.textContent = '';
    // keep the active step in view inside its scroll boxes
    var li = $('.steplist .st.on', pane), sl = $('.steplist', pane);
    if (li && sl) { var t = li.offsetTop - sl.offsetTop; if (t < sl.scrollTop || t > sl.scrollTop + sl.clientHeight - li.offsetHeight) sl.scrollTop = t - sl.clientHeight / 3; }
    var row = $('.srow.on', pane), wrap = $('.seqwrap', pane);
    if (row && wrap) {
      var rb = row.getBoundingClientRect(), wb = wrap.getBoundingClientRect();
      if (rb.top < wb.top + 60 || rb.bottom > wb.bottom - 20) wrap.scrollTop += rb.top - wb.top - wrap.clientHeight / 3;
    }
  }
  function stop() { if (state.timer) { clearInterval(state.timer); state.timer = null; } var b = $('[data-act="play"]', player); if (b) b.textContent = '▶ play'; }
  function act(a) {
    var rows = FLOW[state.scn];
    if (a === 'first') { stop(); setStep(0); }
    else if (a === 'prev') { stop(); setStep(state.i - 1); }
    else if (a === 'next') { stop(); setStep(state.i + 1); }
    else if (a === 'nexthere') {
      stop();
      for (var k = state.i + 1; k < rows.length; k++) { if (rows[k].lit) { setStep(k); return; } }
      for (k = 0; k <= state.i; k++) { if (rows[k].lit) { setStep(k); return; } }
    } else if (a === 'play') {
      if (state.timer) { stop(); return; }
      if (state.i >= rows.length - 1) setStep(0);
      $('[data-act="play"]', player).textContent = '■ pause';
      state.timer = setInterval(function () {
        if (state.i >= FLOW[state.scn].length - 1) { stop(); return; }
        setStep(state.i + 1);
      }, 1400);
    }
  }
  $$('.ctrl button', player).forEach(function (b) { b.addEventListener('click', function () { act(b.dataset.act); }); });
  $$('.tabs .tab').forEach(function (t) { t.addEventListener('click', function () { stop(); activate(t.dataset.scn, 0); }); });
  $$('.steplist .st').forEach(function (li) { li.addEventListener('click', function () { stop(); setStep(+li.dataset.i); }); });
  $$('.srow').forEach(function (r) { r.addEventListener('click', function (e) { if (e.target.closest('a')) return; stop(); setStep(+r.dataset.i); }); });
  function keys(e) {
    if (e.key === 'ArrowRight') { act('next'); e.preventDefault(); }
    else if (e.key === 'ArrowLeft') { act('prev'); e.preventDefault(); }
  }
  player.addEventListener('keydown', keys);
  $$('.flowpane').forEach(function (p) { p.setAttribute('tabindex', '-1'); p.addEventListener('keydown', keys); });
  var first = $('.tabs .tab.on');
  activate(first ? first.dataset.scn : Object.keys(FLOW)[0], 0);
  if (location.hash) setTimeout(function () { reveal(decodeURIComponent(location.hash.slice(1))); }, 0);
  window.VIEWS_FLOW = { activate: activate, setStep: setStep, act: act, state: state, self: self };
})();
