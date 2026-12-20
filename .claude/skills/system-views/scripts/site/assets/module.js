/* module pages (WI-050 iteration 2): details on demand.
   A row or chip with data-xp="<id>" shows or hides its text row #xp-<id> on click (a click on a link inside it follows
   the link). Loaded before assets/site.js, which holds the tooltips, the flow player and the anchor reveal. */
(function () {
  'use strict';
  function toggle(t) {
    var x = document.getElementById('xp-' + t.dataset.xp);
    if (!x) return;
    x.hidden = !x.hidden;
    t.classList.toggle('open', !x.hidden);
    var mc = document.querySelector('a.mapcell[data-reg="' + t.dataset.xp + '"]');
    if (mc) mc.classList.toggle('open', !x.hidden);
  }
  document.addEventListener('click', function (e) {
    var t = e.target.closest && e.target.closest('[data-xp]');
    if (!t || e.target.closest('a, button, summary')) return;
    toggle(t);
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter') return;
    var t = e.target.closest && e.target.closest('[data-xp]');
    if (t && !e.target.closest('a, button')) toggle(t);
  });
  /* a register in the block map: its bit fields open under the map and the register shows */
  document.addEventListener('click', function (e) {
    var c = e.target.closest && e.target.closest('a.mapcell');
    if (!c) return;
    e.preventDefault();
    var h = document.querySelector('.reg > header[data-xp="' + c.dataset.reg + '"]');
    if (!h) return;
    var x = document.getElementById('xp-' + c.dataset.reg);
    if (x && x.hidden) toggle(h);
    c.classList.add('open');
    h.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  });
  document.querySelectorAll('[data-xp]').forEach(function (t) { if (!t.hasAttribute('tabindex')) t.setAttribute('tabindex', '0'); });
  /* an anchor to an item opens its text row */
  function open(id) {
    var rg = id && id.indexOf('.') > 0 && document.querySelector('.reg > header[data-xp="' + id.split('.')[0] + '"]');
    if (rg && document.getElementById('xp-' + id.split('.')[0]).hidden) toggle(rg);
    var row = id && document.querySelector('[data-xp="' + (window.CSS && CSS.escape ? CSS.escape(id) : id) + '"]');
    var x = id && document.getElementById('xp-' + id);
    if (row && x && x.hidden) { x.hidden = false; row.classList.add('open'); }
  }
  /* tabs (WI-062): one section shown; a link to any item opens the section that holds it */
  var tabbed = document.body.classList.contains('tabbed');
  function show(sid) {
    if (!tabbed) return;
    document.querySelectorAll('section.msec').forEach(function (x) { x.classList.toggle('on', x.id === sid); });
    document.querySelectorAll('.mnav .nv').forEach(function (n) {
      var on = n.dataset.tab === sid; n.classList.toggle('on', on); n.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }
  function reveal(id) {
    var el = id && document.getElementById(id);
    var sec = el && (el.matches('section.msec') ? el : el.closest('section.msec'));
    if (sec) { show(sec.id); return true; }
    return false;
  }
  if (tabbed && !reveal(decodeURIComponent(location.hash.slice(1)))) show('spec');
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('button.cref');
    if (!b) return;
    e.preventDefault(); e.stopPropagation();
    var ref = b.dataset.ref;
    function done() { b.classList.add('done'); b.textContent = '✓'; setTimeout(function () { b.classList.remove('done'); b.textContent = '⧉'; }, 1200); }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(ref).then(done, function () { fallback(); });
    else fallback();
    function fallback() { var t = document.createElement('textarea'); t.value = ref; document.body.appendChild(t); t.select();
      try { document.execCommand('copy'); done(); } catch (x) {} t.remove(); }
  }, true);
  window.addEventListener('hashchange', function () { var id = decodeURIComponent(location.hash.slice(1)); reveal(id); open(id);
    var el = document.getElementById(id); if (el) el.scrollIntoView({ block: 'start' }); });
  if (location.hash) open(decodeURIComponent(location.hash.slice(1)));
})();
