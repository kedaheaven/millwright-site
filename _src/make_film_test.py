"""The film block and the hidden film test page, from one source, so the two can never drift apart.

Run from the repository root:

    python -I _src/make_film_test.py            writes film-test-1202/index.html
    python -I _src/make_film_test.py --check    exits 1 if anything below is out of step
    python -I _src/make_film_test.py --apply    writes the film block into index.html (adds it, or replaces the one
                                                there), then writes the test page

The film block lives in _src/film-block/ (film.css, film.html, film.js). The home page carries a copy of it; this
script is the only thing that writes that copy. THE FILM'S LENGTH IS ONE VALUE, FILM_SECONDS below: every place the
page states it is written from that value. After a re-timed film: change FILM_SECONDS, run --apply, run --check.

The test page is the home page, whole, with the film block exactly where it sits there, plus:
  - noindex, nofollow; no canonical link, no social-card tags, no structured data (so it cannot be taken for the home page)
  - a report fixed to the foot of the screen, readable while the film plays, that says what this device did
It is linked from nowhere and is not in sitemap.xml or llms.txt. The folder _src is not published (_config.yml).

Two published states are both in step, and --check passes in each:
  1. test page first: index.html has no film block yet. The test page is built from index.html with the block added.
  2. the home page has the block: it must be, to the byte, what _src/film-block/ gives.
--check also reads the length of assets/film-1080.mp4 and assets/film-720.mp4 when they are there (or in the folder
given with --films <folder>) and fails if it is not FILM_SECONDS to the nearest second.
"""
import io
import os
import re
import struct
import sys

FILM_SECONDS = 93          # the film's length, to the nearest second (93.46 s today). The only place it is written.

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCK = os.path.join(ROOT, "_src", "film-block")
SRC = os.path.join(ROOT, "index.html")
DST = os.path.join(ROOT, "film-test-1202", "index.html")
FILMS = ("film-1080.mp4", "film-720.mp4")

# where the block sits in the home page: each piece goes immediately before its anchor
CSS_ANCHOR = "/* ---------- paper sections ---------- */"
HTML_ANCHOR = '<section class="paper" id="check"'
JS_ANCHOR = "</body>"
# how a block already in the page is found again
CSS_RE = r"/\* -{10} the film: the example week, filmed -{10} \*/\n.*?/\* -{10} end of the film -{10} \*/\n\n"
HTML_RE = r'<section class="film" id="film".*?</section>\n\n'
JS_RE = r"<script>\n// ---- the film: nothing is fetched until the reader presses play.*?</script>\n"

STRIP_CSS = """
<style>
/* test page only: the report fixed to the foot of the screen */
#filmtest{position:fixed;left:0;right:0;bottom:0;z-index:60;max-height:46vh;overflow-y:auto;-webkit-overflow-scrolling:touch;background:var(--ink-2);border-top:1px dashed var(--amber);font-family:var(--mono);font-size:.7rem;line-height:1.42;color:var(--bone);padding:0 max(12px,env(safe-area-inset-left)) env(safe-area-inset-bottom) max(12px,env(safe-area-inset-right))}
#filmtest .ft-bar{position:sticky;top:0;display:flex;align-items:center;gap:14px;padding:7px 0 6px;background:var(--ink-2)}
#filmtest .ft-bar b{font-weight:500;color:var(--amber);margin-right:auto}
#filmtest .ft-bar a{color:var(--bone)}
#filmtest .ft-bar button{font:inherit;color:var(--bone);background:none;border:1px solid var(--rule-2);padding:3px 10px;cursor:pointer}
#filmtest dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:1px 12px;max-width:760px}
#filmtest dt{color:var(--mute);white-space:nowrap}
#filmtest dd{overflow-wrap:anywhere}
#filmtest dd.bad{color:var(--ink);background:var(--amber);font-weight:500;padding-inline:4px}
#filmtest .ft-note{margin:6px 0 8px;color:var(--mute);max-width:760px}
#filmtest.shut dl,#filmtest.shut .ft-note{display:none}
</style>
"""

STRIP_HTML = """<aside id="filmtest" aria-label="Film test report">
  <div class="ft-bar"><b>Test page report</b><a href="#film">Go to the film</a><button type="button" id="ft-toggle" aria-expanded="true">Hide</button></div>
  <dl id="ft-out"><dt>Report</dt><dd>needs JavaScript</dd></dl>
  <p class="ft-note">Not part of the home page. A marked line is one to look at. This report cannot know how many bytes were fetched (a browser does not tell a page that for a film), where the ring switch or the volume keys are set, or whether anything was heard. "Before play" reads the film's own state and the page's list of requests; a fetch that shows in neither would not be seen.</p>
</aside>
"""

STRIP_JS = r"""
<script>
// test page only: what this device did with the film
(function () {
  var box = document.getElementById('film'), v = box && box.querySelector('video'), out = document.getElementById('ft-out');
  var panel = document.getElementById('filmtest'), toggle = document.getElementById('ft-toggle');
  if (!v || !out) return;
  var now = function () { return performance.now(); };
  var T = { tap: 0, playing: 0, frame: 0 }, waits = 0, stalls = 0, lastFailed = '';
  var freezes = 0, longest = 0, fz = 0, lastT = -1, lastMove = 0;
  var earlyEvent = '', earlySigns = [], looks = 0;
  var btn = box.querySelector('.film-play');
  // Was any of the film fetched before the press? Three signs, any one of which says yes:
  //   the film element itself holds something (a known length, loaded seconds, a ready state above 0);
  //   the element reported an event it only reports once film data has arrived;
  //   the page's own list of requests holds a film file (a fetch made by a script or a preload link).
  ['loadedmetadata', 'loadeddata', 'progress', 'canplay'].forEach(function (n) {
    v.addEventListener(n, function () { if (!T.tap && !earlyEvent) earlyEvent = n; });
  });
  function signs() {
    var s = [], secs = 0, k = 0, i;
    if (v.readyState > 0) s.push('ready state ' + v.readyState);
    if (isFinite(v.duration)) s.push('length already known');
    for (i = 0; i < v.buffered.length; i++) secs += v.buffered.end(i) - v.buffered.start(i);
    if (v.buffered.length) s.push(secs.toFixed(1) + ' s already loaded');
    if (earlyEvent) s.push('the film reported ' + earlyEvent);
    if (performance.getEntriesByType) performance.getEntriesByType('resource').forEach(function (e) {
      if (/film-[^\/]*\.mp4(\?|$)/.test(e.name)) k++;
    });
    if (k) s.push(k + ' film request' + (k > 1 ? 's' : '') + ' in the page\'s list');
    return s;
  }
  function look() { var s = signs(); looks++; if (s.length >= earlySigns.length) earlySigns = s.length ? s : earlySigns; }
  function mark() { if (!T.tap) { look(); T.tap = now(); } }
  // on the block, in the capture phase: this runs before the page's own handler asks the film to play
  if (btn) box.addEventListener('click', function (e) { if (btn.contains(e.target)) mark(); }, true);
  v.addEventListener('play', mark);
  v.addEventListener('playing', function () { if (!T.playing) T.playing = now(); });
  // the first picture after the press (a film fetched early may already have shown the browser a frame)
  function onFrame(t) { if (T.tap) T.frame = t; else v.requestVideoFrameCallback(onFrame); }
  if (v.requestVideoFrameCallback) v.requestVideoFrameCallback(onFrame);
  else v.addEventListener('timeupdate', function () { if (!T.frame && v.currentTime > 0) T.frame = now(); });
  v.addEventListener('waiting', function () { if (T.playing) waits++; });
  v.addEventListener('stalled', function () { stalls++; });
  // a source the browser passes over (the small file on a wide screen) also reports an error, so a failed source
  // counts only while the film has no source left at all
  Array.prototype.forEach.call(v.querySelectorAll('source'), function (s) {
    s.addEventListener('error', function () { lastFailed = s.getAttribute('src'); });
  });
  function fault() {
    if (v.error) return 'FILM ERROR ' + v.error.code;
    if (lastFailed && v.networkState === 3) return 'COULD NOT LOAD ' + lastFailed;
    return '';
  }
  // a freeze: the film is meant to be running and its picture time has not moved for a quarter second
  setInterval(function () {
    var t = now(), running = T.playing && !v.paused && !v.ended && !v.seeking;
    if (!running) { fz = 0; lastMove = t; lastT = v.currentTime; return; }
    if (v.currentTime !== lastT) { lastT = v.currentTime; lastMove = t; fz = 0; return; }
    if (t - lastMove >= 250) {
      if (!fz) { fz = lastMove; freezes++; }
      if (t - fz > longest) longest = t - fz;
    }
  }, 100);
  function sec(ms) { return (ms / 1000).toFixed(2) + ' s'; }
  function row(k, val, bad) { return '<dt>' + k + '</dt><dd' + (bad ? ' class="bad"' : '') + '>' + String(val).replace(/&/g, '&amp;').replace(/</g, '&lt;') + '</dd>'; }
  function render() {
    var h = '', q = v.getVideoPlaybackQuality ? v.getVideoPlaybackQuality() : null;
    var err = fault();
    if (!T.tap) look();
    var state = !T.tap ? 'not started' : v.ended ? 'finished' : v.paused ? 'paused' : 'playing';
    h += row('State', (err ? err + '; ' : '') + state + ', ' + v.currentTime.toFixed(1) + ' of ' + (isFinite(v.duration) ? v.duration.toFixed(1) : '?') + ' s', !!err);
    h += row('Before play', earlySigns.length ? 'FETCHED EARLY: ' + earlySigns.join('; ')
      : 'nothing fetched ' + (T.tap ? 'when play was pressed' : 'so far') + ': the film was empty and the page\'s list held no film (checked ' + looks + ' times)', earlySigns.length > 0);
    h += row('File', v.currentSrc ? v.currentSrc.replace(/^.*\//, '') + (v.videoWidth ? ', ' + v.videoWidth + ' x ' + v.videoHeight : '') : 'none yet');
    h += row('Press to picture', T.tap ? (T.frame ? sec(T.frame - T.tap) : T.playing ? sec(T.playing - T.tap) + ' (to playing)' : 'waiting, ' + sec(now() - T.tap) + ' so far') : 'not pressed');
    h += row('Freezes', freezes + ', longest ' + sec(longest) + ' (waiting ' + waits + ', stalled ' + stalls + ')', freezes > 0);
    var quiet = v.muted || v.volume === 0;
    h += row('Sound', T.tap ? (v.muted ? 'MUTED by the page or the film\'s own control' : v.volume === 0 ? 'VOLUME AT ZERO on the film\'s own control' : 'not muted, volume ' + v.volume.toFixed(2)) : 'not started', !!T.tap && quiet);
    if (q) h += row('Frames', q.totalVideoFrames + ' shown, ' + q.droppedVideoFrames + ' dropped', q.droppedVideoFrames * 20 > q.totalVideoFrames);
    var ahead = 0;
    for (var i = 0; i < v.buffered.length; i++) if (v.buffered.start(i) <= v.currentTime && v.buffered.end(i) >= v.currentTime) ahead = v.buffered.end(i) - v.currentTime;
    h += row('Loaded ahead', ahead.toFixed(1) + ' s');
    h += row('Screen', window.innerWidth + ' x ' + window.innerHeight + ' at ' + (window.devicePixelRatio || 1) + 'x');
    out.innerHTML = h;
    // the page keeps room under its last line for the report, so nothing is left behind it
    if (panel) document.body.style.paddingBottom = panel.offsetHeight + 'px';
  }
  // a short screen (a phone on its side) cannot hold the film and the report together: there it starts folded
  if (panel && toggle && window.innerHeight < 520) { panel.className = 'shut'; toggle.textContent = 'Show'; toggle.setAttribute('aria-expanded', 'false'); }
  render(); setInterval(render, 500);
  if (toggle && panel) toggle.addEventListener('click', function () {
    var shut = panel.className !== 'shut';
    panel.className = shut ? 'shut' : '';
    toggle.textContent = shut ? 'Show' : 'Hide';
    toggle.setAttribute('aria-expanded', shut ? 'false' : 'true');
    render();
  });
})();
</script>
"""


def fail(msg):
    sys.exit("make_film_test: " + msg)


def read(path):
    # a Windows checkout may hand back CRLF line ends; everything here works in LF, and writes LF
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def length_words(seconds):
    """93 -> ('1 min 33 s', '1 minute 33 seconds')"""
    m, s = divmod(int(seconds), 60)
    short = " ".join(p for p in ("%d min" % m if m else "", "%d s" % s if s or not m else "") if p)
    long_ = " ".join(p for p in ("%d minute%s" % (m, "" if m == 1 else "s") if m else "",
                                 "%d second%s" % (s, "" if s == 1 else "s") if s or not m else "") if p)
    return short, long_


def pieces():
    short, long_ = length_words(FILM_SECONDS)
    html = read(os.path.join(BLOCK, "film.html"))
    if html.count("{{SHORT}}") != 1 or html.count("{{LONG}}") != 2:
        fail("film.html must hold {{SHORT}} once and {{LONG}} twice")
    html = html.replace("{{SHORT}}", short).replace("{{LONG}}", long_)
    css, js = read(os.path.join(BLOCK, "film.css")), read(os.path.join(BLOCK, "film.js"))
    for name, text, pat in (("film.css", css, CSS_RE), ("film.html", html, HTML_RE), ("film.js", js, JS_RE)):
        m = re.match(pat, text, flags=re.S)
        if not m or m.end() != len(text):
            fail("_src/film-block/%s does not start and end the way this script finds it again" % name)
    return css, html, js


def has_block(page):
    return 'id="film"' in page or ".film-frame" in page


def without_block(page):
    for pat, what in ((CSS_RE, "styles"), (HTML_RE, "section"), (JS_RE, "script")):
        page, n = re.subn(pat, "", page, flags=re.S)
        if n != 1:
            fail("the home page's film %s were not found once (found %d)" % (what, n))
    return page


def with_block(base):
    if has_block(base):
        fail("internal: block still present")
    for anchor, piece in zip((CSS_ANCHOR, HTML_ANCHOR, JS_ANCHOR), pieces()):
        if base.count(anchor) != 1:
            fail("anchor not found once in the home page: " + anchor)
        base = base.replace(anchor, piece + anchor)
    return base


def sub_once(text, pattern, repl, what, flags=0):
    new, n = re.subn(pattern, lambda m: repl, text, flags=flags)
    if n != 1:
        fail("expected 1 of %s, found %d" % (what, n))
    return new


def test_page(home):
    t = home
    t = sub_once(t, r"<title>[^<]*</title>",
                 '<title>Film test | Millwright</title>\n<meta name="robots" content="noindex, nofollow">', "title")
    t = sub_once(t, r'<link rel="canonical"[^>]*>\r?\n', "", "canonical link")
    if len(re.findall(r'<meta (?:property="og:|name="twitter:)[^>]*>\r?\n', t)) < 8:
        fail("social tags not found")
    t = re.sub(r'<meta (?:property="og:|name="twitter:)[^>]*>\r?\n', "", t)
    t = sub_once(t, r'<script type="application/ld\+json">.*?</script>\r?\n', "", "structured data", flags=re.S)
    t = sub_once(t, r"</head>", STRIP_CSS.strip("\n") + "\n</head>", "head end")
    t = sub_once(t, r"</body>", STRIP_HTML + STRIP_JS.strip("\n") + "\n</body>", "body end")
    for must_not in ('rel="canonical"', "og:title", "application/ld+json"):
        if must_not in t:
            fail("still present: " + must_not)
    return t


def mp4_seconds(path):
    """Length of an MP4 from its movie header (moov > mvhd). None if it cannot be read."""
    try:
        with open(path, "rb") as f:
            size = os.path.getsize(path)
            pos = 0
            while pos + 8 <= size:
                f.seek(pos)
                n, kind = struct.unpack(">I4s", f.read(8))
                head = 8
                if n == 1:
                    n = struct.unpack(">Q", f.read(8))[0]
                    head = 16
                elif n == 0:
                    n = size - pos
                if n < head:
                    return None
                if kind == b"moov":
                    body = f.read(min(n - head, 4096))
                    i = body.find(b"mvhd")
                    if i < 0:
                        return None
                    ver = body[i + 4]
                    if ver == 1:
                        scale, dur = struct.unpack(">IQ", body[i + 24:i + 36])
                    else:
                        scale, dur = struct.unpack(">II", body[i + 16:i + 24])
                    return dur / float(scale) if scale else None
                pos += n
    except (OSError, struct.error, IndexError):
        return None
    return None


def main():
    args = sys.argv[1:]
    films_dir = os.path.join(ROOT, "assets")
    if "--films" in args:
        films_dir = args[args.index("--films") + 1]
    home = read(SRC)

    if "--apply" in args:
        base = without_block(home) if has_block(home) else home
        new = with_block(base)
        write(SRC, new)
        write(DST, test_page(new))
        print("wrote the film block into index.html%s, and the test page" % ("" if new != home else " (no change)"))
        return

    if has_block(home):
        expected = with_block(without_block(home))
        in_step = expected == home
        state = "the home page carries the film block" + ("" if in_step else ", BUT IT IS NOT WHAT _src/film-block GIVES")
    else:
        expected, in_step = with_block(home), True
        state = "the home page has no film block yet (test page first)"
    page = test_page(expected)

    if "--check" in args:
        ok = in_step
        print(state)
        if not in_step:
            print("  run: python -I _src/make_film_test.py --apply")
        try:
            current = read(DST) == page
        except OSError:
            current = False
        print("the test page is current" if current else "the test page is STALE: run python -I _src/make_film_test.py")
        ok = ok and current
        short, long_ = length_words(FILM_SECONDS)
        stated = (page.count(short + ", with sound"), page.count(long_))
        if stated != (1, 2):
            print("the film's length is not stated the expected 1 + 2 times in the test page: %r" % (stated,))
            ok = False
        seen = 0
        for name in FILMS:
            p = os.path.join(films_dir, name)
            if not os.path.isfile(p):
                continue
            seen += 1
            secs = mp4_seconds(p)
            if secs is None:
                print("%s: LENGTH COULD NOT BE READ" % name)
                ok = False
            elif int(round(secs)) != FILM_SECONDS:
                print("%s is %.2f s BUT THE PAGE SAYS %s (FILM_SECONDS = %d): change FILM_SECONDS, then --apply"
                      % (name, secs, short, FILM_SECONDS))
                ok = False
            else:
                print("%s is %.2f s; the page says %s" % (name, secs, short))
        if not seen:
            print("no film file in %s: the stated length (%s) was not compared with a film" % (films_dir, short))
        print("PASS" if ok else "FAIL")
        sys.exit(0 if ok else 1)

    if not in_step:
        fail("the home page's film block is not what _src/film-block gives; run with --apply")
    write(DST, page)
    print("wrote %s (%d bytes); %s" % (DST, len(page.encode("utf-8")), state))


if __name__ == "__main__":
    main()
