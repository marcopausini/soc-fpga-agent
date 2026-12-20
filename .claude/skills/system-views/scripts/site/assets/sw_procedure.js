/* WI-050 S3: the procedure view (sw_procedure.py). A click on a message of the sequence diagram shows its
   requirements and issues below the diagram. Static: no step player (S4). */
(function () {
  'use strict';
  function init(sec) {
    var msgs = sec.querySelectorAll('.seq .q-msg');
    var dets = sec.querySelectorAll('.swp-det');
    function pick(n) {
      for (var i = 0; i < msgs.length; i++) msgs[i].classList.toggle('on', msgs[i].getAttribute('data-step') === n);
      for (var j = 0; j < dets.length; j++) dets[j].hidden = dets[j].getAttribute('data-step') !== n;
    }
    for (var i = 0; i < msgs.length; i++) {
      msgs[i].addEventListener('click', function () { pick(this.getAttribute('data-step')); });
      msgs[i].addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(this.getAttribute('data-step')); }
      });
    }
    if (msgs.length) pick(msgs[0].getAttribute('data-step'));
  }
  function all() {
    var s = document.querySelectorAll('section.swp');
    for (var i = 0; i < s.length; i++) init(s[i]);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', all); else all();
  window.VIEWS_PROCEDURE = { init: init };
})();
