/* software page, tab "Driver index" (WI-050 step S5): filter by module, hover card of a method.
   Self-contained: works on every .swd block of the page; uses data-swd-* attributes only (no clash with site.js). */
(function () {
  'use strict';
  function init(root) {
    var tip = root.querySelector('.swd-tip');
    var rows = Array.prototype.slice.call(root.querySelectorAll('tr[data-swd-group]'));
    var btns = Array.prototype.slice.call(root.querySelectorAll('[data-swd-f]'));
    function show(f) {
      rows.forEach(function (r) {
        var g = r.getAttribute('data-swd-group');
        var on = f === '*' || g === f || (f === 'el-*' && g.indexOf('el-') === 0);
        r.classList.toggle('swd-off', !on);
      });
      btns.forEach(function (b) {
        var on = b.getAttribute('data-swd-f') === f;
        b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
    }
    btns.forEach(function (b) { b.addEventListener('click', function () { show(b.getAttribute('data-swd-f')); }); });
    show('*');
    if (!tip) return;
    function place(e) {
      var w = tip.offsetWidth, h = tip.offsetHeight, x = e.clientX + 14, y = e.clientY + 16;
      if (x + w > window.innerWidth - 4) x = e.clientX - w - 14;
      if (y + h > window.innerHeight - 4) y = e.clientY - h - 12;
      tip.style.left = Math.max(4, x) + 'px';
      tip.style.top = Math.max(4, y) + 'px';
    }
    Array.prototype.forEach.call(root.querySelectorAll('[data-swd-tip]'), function (el) {
      el.addEventListener('mouseenter', function (e) { tip.innerHTML = el.getAttribute('data-swd-tip'); tip.hidden = false; place(e); });
      el.addEventListener('mousemove', place);
      el.addEventListener('mouseleave', function () { tip.hidden = true; });
    });
    // a link to #m-<method id> opens the row even when a filter hides it
    function reveal() {
      var id = decodeURIComponent(location.hash.slice(1));
      if (id.indexOf('m-') !== 0) return;
      var r = document.getElementById(id);
      if (r && root.contains(r) && r.classList.contains('swd-off')) { show('*'); r.scrollIntoView({ block: 'center' }); }
    }
    window.addEventListener('hashchange', reveal);
    reveal();
  }
  function start() { Array.prototype.forEach.call(document.querySelectorAll('.swd'), init); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
