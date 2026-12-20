/* Projections (WI-050 S2): the software page. Three tabs by the hash (#tab-procedures, #tab-matrix, #tab-drivers);
   a procedure by its identifier (#<id>) opens its procedure view (S3, in #pane-pv) in place of tab 1;
   hover cards from window.SW (built from software.json only); hovering a tile lights its goal subtree. */
(function () {
  'use strict';
  var SW = window.SW || { nodes: {}, methods: {}, calls: {} };
  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  var tip = $('#tip');

  // ---- tabs
  function show(view, pid) {
    var pv = view === 'pv';
    $('#pane-proc').hidden = view !== 'proc';
    $('#pane-matrix').hidden = view !== 'matrix';
    $('#pane-drivers').hidden = view !== 'drivers';
    $('#pane-pv').hidden = !pv;
    $$('#pane-pv section.swp').forEach(function (s) { s.hidden = !pv || s.id !== pid; });
    $$('.vtab').forEach(function (t) {
      var on = t.dataset.view === (pv ? 'proc' : view); t.classList.toggle('on', on); t.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    document.body.dataset.view = view;
    if (pv) { var p = $('#pane-pv'); if (p) p.scrollTop = 0; }
  }
  function route() {
    var h = decodeURIComponent(location.hash.slice(1));
    if (h === 'tab-matrix') show('matrix');
    else if (h === 'tab-drivers') show('drivers');
    else if (h === 'tab-procedures' || !h) show('proc');
    else if (SW.nodes[h] && SW.nodes[h].proc && document.getElementById(h) && document.getElementById(h).matches('#pane-pv section.swp')) show('pv', h);
    else if (SW.nodes[h]) show('proc');
    if (h === 'tab-matrix' || h === 'tab-procedures' || h === 'tab-drivers' ) window.scrollTo(0, 0);
  }
  window.addEventListener('hashchange', route);

  // ---- goal panels folded by default; the toggle opens one
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('.swtog'); if (!b) return;
    var g = b.closest('.swg'), open = g.classList.toggle('fold') === false;
    b.setAttribute('aria-expanded', open ? 'true' : 'false');
  });

  // ---- hover cards
  function node(id) {
    var n = SW.nodes[id]; if (!n) return '';
    var kids = (n.children || []).map(function (c) { return SW.nodes[c] ? SW.nodes[c].name : c; });
    var o = '<b>' + esc(n.name) + '</b> <span class="mono">' + esc(id) + '</span><br>' + esc(n.level) + ' · ' + esc(n.actor);
    if (n.proc) {
      o += '<dl class="swkv"><dt>trigger</dt><dd>' + esc(n.trigger) + '</dd><dt>outcome</dt><dd>' + esc(n.outcome) +
        '</dd><dt>state</dt><dd>' + esc(n.state) + '</dd></dl>';
    } else o += '<br><i>no procedure yet</i>';
    if (kids.length) o += '<div class="swkids">invokes: ' + kids.map(esc).join(' · ') + '</div>';
    return o;
  }
  function method(mid) {
    var m = SW.methods[mid]; if (!m) return '';
    return '<b class="mono">' + esc(mid) + '</b><br>' + esc(m.group) + ' · ' + esc(m.kind) +
      '<dl class="swkv"><dt>access</dt><dd>' + esc(m.access) + '</dd><dt>owner</dt><dd>' +
      esc(m.ownerKind === 'id' && SW.nodes[m.owner] ? SW.nodes[m.owner].name + ' (' + m.owner + ')' : m.owner) +
      '</dd><dt>purpose</dt><dd>' + esc(m.purpose) + '</dd></dl>';
  }
  function cell(pid, mid) {
    var c = (SW.calls[pid] || {})[mid], m = SW.methods[mid] || {};
    var o = '<b>' + esc(SW.nodes[pid] ? SW.nodes[pid].name : pid) + '</b> <span class="mono">' + esc(pid) + '</span><br>' +
      '<span class="mono">' + esc(mid) + '</span>';
    if (!c) return o + '<br>no call' + (m.ownerKind === 'id' && m.owner === pid ? ' · owner of this write' : '');
    var non = c.nonOwner === true ? 'yes' : (c.nonOwner === false ? 'no' : c.nonOwner);
    return o + '<dl class="swkv"><dt>steps</dt><dd>' + esc(c.steps.join(', ')) + '</dd><dt>access</dt><dd>' + esc(c.access) +
      '</dd><dt>owner</dt><dd>' + esc(c.owner === true ? 'this procedure' : (c.owner === false ? (m.owner || 'no') : c.owner)) +
      '</dd><dt>write by a non-owner</dt><dd>' + esc(non) + '</dd></dl>';
  }
  function place(e) {
    var w = tip.offsetWidth, h = tip.offsetHeight, x = e.clientX + 14, y = e.clientY + 16;
    if (x + w > innerWidth - 8) x = Math.max(8, e.clientX - w - 14);
    if (y + h > innerHeight - 8) y = Math.max(8, e.clientY - h - 12);
    tip.style.left = x + 'px'; tip.style.top = y + 'px';
  }
  function subtree(id, acc) {
    acc = acc || {}; if (acc[id]) return acc; acc[id] = 1;
    ((SW.nodes[id] || {}).children || []).forEach(function (c) { subtree(c, acc); });
    return acc;
  }
  function light(id) {
    var s = id ? subtree(id) : {};
    $$('#pane-proc [data-pid]').forEach(function (el) { el.classList.toggle('hl', !!s[el.dataset.pid]); });
    document.body.classList.toggle('lit', !!id);
  }
  document.addEventListener('mouseover', function (e) {
    var el = e.target.closest('[data-pid],[data-mid]'), html = '';
    if (!el) { tip.hidden = true; light(null); return; }
    if (el.matches('td[data-mid]')) {
      var tr = el.closest('tr[data-pid]');
      html = tr ? cell(tr.dataset.pid, el.dataset.mid) : method(el.dataset.mid);
    } else if (el.dataset.mid) html = method(el.dataset.mid);
    else { html = node(el.dataset.pid); if (el.closest('#pane-proc')) light(el.dataset.pid); }
    if (!html) { tip.hidden = true; return; }
    tip.innerHTML = html; tip.hidden = false; place(e);
  });
  document.addEventListener('mousemove', function (e) { if (!tip.hidden) place(e); });

  // ---- a chip or a goal tile opens its procedure (the chip sits inside the tile's link)
  document.addEventListener('click', function (e) {
    var ch = e.target.closest('.swch');
    if (ch) {
      e.preventDefault(); e.stopPropagation();
      if (SW.nodes[ch.dataset.pid] && SW.nodes[ch.dataset.pid].proc) location.hash = '#' + encodeURIComponent(ch.dataset.pid);
    }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && document.body.dataset.view === 'pv') location.hash = '#tab-procedures';
  });

  // ---- moved-on banner (as on the other pages)
  var head = window.VIEWS_HEAD, rev = document.body.dataset.rev;
  if (head && head.rev && rev && head.rev.slice(0, 7) !== rev.slice(0, 7) || /[?&]stale\b/.test(location.search)) {
    $('#stale').hidden = false;
    $('#stale-detail').textContent = 'Built from ' + (rev || '').slice(0, 7) + '; newest ' + ((head && head.rev) || '').slice(0, 7) + '.';
  }

  route();
})();
