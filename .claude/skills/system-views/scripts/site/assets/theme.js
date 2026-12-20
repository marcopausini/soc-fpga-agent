/* Projections (WI-050 mock-up, round 2): the theme switch.
   Loaded in <head> so the page paints in the right theme. The reader's choice is kept in localStorage
   under one key for all pages; until the reader picks one, each page uses its own default
   (<html data-theme-default>: dark on the home page, light on the module pages). */
(function () {
  'use strict';
  var KEY = 'views:theme';
  var root = document.documentElement;
  function stored() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function apply(t) {
    root.setAttribute('data-theme', t);
    var b = document.getElementById('theme');
    if (b) {
      b.setAttribute('aria-pressed', t === 'dark' ? 'true' : 'false');
      b.setAttribute('title', 'Theme: ' + t + '. Switch to ' + (t === 'dark' ? 'light' : 'dark') + '; kept for all pages.');
    }
  }
  var s = stored();
  apply(s === 'light' || s === 'dark' ? s : (root.getAttribute('data-theme-default') || 'light'));
  document.addEventListener('DOMContentLoaded', function () {
    var b = document.getElementById('theme');
    if (!b) return;
    apply(root.getAttribute('data-theme'));
    b.addEventListener('click', function () {
      var t = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      try { localStorage.setItem(KEY, t); } catch (e) { /* storage off: the switch holds for this page only */ }
      apply(t);
    });
  });
  window.VIEWS_THEME = { key: KEY, apply: apply };
})();
