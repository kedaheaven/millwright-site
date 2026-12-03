"""The film block on the home page, written from one source.

Run from the repository root:

    python -I _src/make_film.py --check    exits 1 if anything below is out of step
    python -I _src/make_film.py --apply    writes the film block into index.html (adds it, or replaces the one there)

The film block lives in _src/film-block/ (film.css, film.html, film.js). The home page carries a copy of it; this
script is the only thing that writes that copy. Edit the block there, then run --apply. The folder _src is not
published (_config.yml).

THE FILM'S LENGTH IS ONE VALUE, FILM_SECONDS below: every place the page states it is written from that value.
After a re-timed film: change FILM_SECONDS, run --apply, run --check.

THE FILM FILES ARE NAMED IN TWO PLACES that --check holds together: FILMS below, and the two <source> lines of
_src/film-block/film.html. A changed film gets new file names (a phone that has the old file cached would otherwise
go on playing it): put the new files in assets/, change those two lines and FILMS, run --apply, run --check.
The still (assets/film-poster.jpg) is named on the two <img> lines of film.html and nowhere else; a new still under
a new name means those two lines, then --apply.

--check passes when:
  - the home page's block is, to the byte, what _src/film-block/ gives;
  - the page states the film's length once in short form and twice in long form;
  - the block names each file in FILMS once, and no other film file;
  - each of those files is in assets/ (or in the folder given with --films <folder>) and is FILM_SECONDS long to
    the nearest second.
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
FILMS = ("film-1080-r4.mp4", "film-720-r4.mp4")     # the film files in assets/, as film.html names them

# where the block sits in the home page: each piece goes immediately before its anchor
CSS_ANCHOR = "/* ---------- paper sections ---------- */"
HTML_ANCHOR = '<section class="paper" id="check"'
JS_ANCHOR = "</body>"
# how a block already in the page is found again
CSS_RE = r"/\* -{10} the film: the example week, filmed -{10} \*/\n.*?/\* -{10} end of the film -{10} \*/\n\n"
HTML_RE = r'<section class="film" id="film".*?</section>\n\n'
JS_RE = r"<script>\n// ---- the film: nothing is fetched until the reader presses play.*?</script>\n"


def fail(msg):
    sys.exit("make_film: " + msg)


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
        print("wrote the film block into index.html%s" % ("" if new != home else " (no change)"))
        return

    if "--check" not in args:
        sys.exit("usage: python -I _src/make_film.py --check | --apply   (see the top of this file)")

    ok = True
    if not has_block(home):
        print("the home page has NO film block: run python -I _src/make_film.py --apply")
        print("FAIL")
        sys.exit(1)
    if with_block(without_block(home)) == home:
        print("the home page carries the film block")
    else:
        print("the home page carries the film block, BUT IT IS NOT WHAT _src/film-block GIVES")
        print("  run: python -I _src/make_film.py --apply")
        ok = False
    short, long_ = length_words(FILM_SECONDS)
    stated = (home.count(short + ", with sound"), home.count(long_))
    if stated != (1, 2):
        print("the film's length is not stated the expected 1 + 2 times in the home page: %r" % (stated,))
        ok = False
    named = sorted(re.findall(r'<source src="/assets/([^"]+\.mp4)"', pieces()[1]))
    if named != sorted(FILMS):
        print("the block names %r BUT FILMS IS %r: make them the same, then --apply" % (named, sorted(FILMS)))
        ok = False
    for name in FILMS:
        p = os.path.join(films_dir, name)
        if not os.path.isfile(p):
            print("%s IS NOT IN %s: the page would name a film that is not there" % (name, films_dir))
            ok = False
            continue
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
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
