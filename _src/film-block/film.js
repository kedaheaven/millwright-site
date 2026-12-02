<script>
// ---- the film: nothing is fetched until the reader presses play; then it plays from the site, with sound and the
// browser's own controls. It is streamed, never held in memory like the two short loops (it is far too large for that).
// This script stands alone, so a fault anywhere else on the page still leaves the film playable; and if this script
// does not run, the browser's own controls are already on the still.
(function () {
  var box = document.getElementById('film');
  var v = box && box.querySelector('video'), btn = box && box.querySelector('.film-play');
  if (!v || !btn || !v.play) return;
  var started = false;
  v.controls = false;
  box.className += ' ready';
  function back() {            // the film could not start: the still and its button come back, to try again
    started = false; v.controls = false; btn.hidden = false;
  }
  btn.addEventListener('click', function () {
    if (started) return;
    started = true;
    btn.hidden = true;
    v.controls = true;
    v.muted = false;
    if (v.error || v.networkState === 3) v.load();      // a second try after a failure
    var p = v.play();
    // a refusal leaves the browser's controls on the still, one press away; nothing else is done about it
    if (p && p.catch) p.catch(function () {});
    try { v.focus({ preventScroll: true }); } catch (err) {}
  });
  v.addEventListener('error', back);
  var last = v.querySelector('source:last-of-type');
  if (last) last.addEventListener('error', back);
  // sound from a film that has left the screen is a nuisance: pause it there, unless the reader has put it
  // full screen or in its own floating window. It is never started again by the page.
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (e.isIntersecting || v.paused) return;
        var away = document.fullscreenElement || document.webkitFullscreenElement || document.pictureInPictureElement ||
          v.webkitDisplayingFullscreen || (v.webkitPresentationMode && v.webkitPresentationMode !== 'inline');
        if (!away) v.pause();
      });
    }, { threshold: 0 }).observe(box.querySelector('.film-frame'));
  }
})();
</script>
