# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""artifact-page-kit build helpers: the pieces every one-file page build repeats.

A build reads its own files, calls these, and writes one HTML file:
  css, shell, _, _ = rewrite_asset_refs(css, shell)     links to assets/NAME.webp become names the loader looks up
  script = read_kit("web", "assets.js") + join_feature_files("src/app")
  tail = packs_html({"core": read_pictures("art")})     the pictures, as the loader expects them
  write_page("index.html", head + shell + script + tail)
example/build.py is a whole page built this way."""
import base64, html as _html, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
PAGE_LIMIT = 16 * 1024 * 1024   # a larger page needs a new Claude Code (docs/FIELD_NOTES.md)

# a picture link as people write it: with or without quotes (typed as &quot; inside a style attribute), spaces or "./"
_Q = r"""(?:["']|&quot;|&\#0?39;)?"""
_LINK = r"(?:\./)?assets/([A-Za-z0-9_-]+)\.webp"
_CSS_URL = re.compile(r"url\(\s*%s\s*%s\s*%s\s*\)" % (_Q, _LINK, _Q), re.I)
_IMG_SRC = re.compile(r"""(?<![\w-])src\s*=\s*(?:"\s*%s\s*"|'\s*%s\s*'|%s(?=[\s>]))""" % (_LINK, _LINK, _LINK), re.I)
_IMG_TAG = re.compile(r"<img\b[^>]*>", re.I)
_INTO = r"(?:\.{0,2}/)*assets/"
_LEFT = (re.compile(r"(?<![\w/.:-])%s[^\s\"'`()<>&]*\.\w{2,5}" % _INTO),            # anywhere, when the name is a plain one
         re.compile(r"""(?:["'`]|&quot;|&\#0?39;)\s*(%s[^"'`<>\n&]*)""" % _INTO),   # in quotes, whatever the name: a script's "assets/" + name too
         re.compile(r"""url\(\s*(%s[^"'`<>\n;{}]*)\)""" % _INTO, re.I))
_COMMENT = re.compile(r"(?<![\w*])/\*.*?\*/|<!--.*?-->", re.S)   # not the "/*" of accept="image/*"
_NAME = re.compile(r"[A-Za-z0-9_-]+")


def kit_file(*parts):
    """the path of a file shipped in this kit, e.g. kit_file('web', 'assets.js')"""
    return os.path.join(KIT, *parts)


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_kit(*parts):
    return _read(kit_file(*parts))


def _ends_line(text):
    return text if not text or text.endswith("\n") else text + "\n"


def join_feature_files(app_dir):
    """src/app/*.js feature files, joined in name order inside one closure with "use strict", so they share one scope.
    A file without a last line break gets one, so its last line can't swallow the next file's first."""
    names = sorted(f for f in os.listdir(app_dir) if f.endswith(".js") and not f.startswith("."))
    return '\n(function () {\n"use strict";\n' + "".join(_ends_line(_read(os.path.join(app_dir, f))) for f in names) + "})();\n"


# ---------- pictures ----------
def leftover_asset_refs(text):
    """files under assets/ that text (CSS, markup or a finished page) still points to, comments aside. The Claude iPhone
    app serves none of them."""
    text = _COMMENT.sub(" ", text)
    found = {f.strip() for pattern in _LEFT for f in pattern.findall(text)}
    return sorted(f for f in found if not any(f != g and f.startswith(g) and not g.endswith("/") for g in found))   # "a.webp 2x" is a.webp


def rewrite_asset_refs(css, shell, strict=True):
    """url(assets/NAME.webp) becomes var(--a-NAME,none), in CSS and in the markup's own styles; src="assets/NAME.webp"
    becomes data-a="NAME". Quotes, spaces, hyphens in names and a leading "./" are all fine.
    Returns (css, shell, css_count, html_count). Raises when any other link into assets/ is left (a .png, a srcset, a
    picture in a subfolder), because that picture would be missing on a phone. strict=False leaves them."""
    css, n_css = _CSS_URL.subn(r"var(--a-\1,none)", css)
    shell, n_style = _CSS_URL.subn(r"var(--a-\1,none)", shell)
    n_img = 0

    def picture(tag):
        nonlocal n_img
        new, n = _IMG_SRC.subn(lambda m: 'data-a="%s"' % (m[1] or m[2] or m[3]), tag[0])
        n_img += n
        return new
    shell = _IMG_TAG.sub(picture, shell)
    left = leftover_asset_refs(css) + leftover_asset_refs(shell)
    if strict and left:
        raise ValueError("these links into assets/ can't be carried inside the page: %s. Use a .webp straight inside "
                         "assets/, in url(...) or an <img src>" % ", ".join(left))
    return css, shell, n_css, n_style + n_img


_OTHER_PICTURES = re.compile(r"\.(png|apng|jpe?g|jpe|jfif|pjp(eg)?|jxl|gif|avif|svgz?|hei[cf]|tiff?|bmp|ico|psd)$", re.I)


def read_pictures(art_dir, names=None):
    """{name: base64} for every .webp in art_dir, or for the names given. Raises on a picture of another type, and on a
    .webp that isn't one, which would otherwise be missing from the page without a word."""
    files = sorted(f for f in os.listdir(art_dir) if not f.startswith("."))
    webp = {f[:-5]: f for f in files if f.lower().endswith(".webp")}
    if names is None:
        other = [f for f in files if _OTHER_PICTURES.search(f)]
        if other:
            raise ValueError("only .webp pictures can be packed; convert these first: " + ", ".join(other))
        names = webp
    gone = [n for n in names if n not in webp]
    if gone:
        raise ValueError("no .webp in %s for: %s" % (art_dir, ", ".join(gone)))
    out = {}
    for name in names:
        with open(os.path.join(art_dir, webp[name]), "rb") as f:
            data = f.read()
        if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
            raise ValueError("%s is named .webp and is another kind of file" % webp[name])
        out[name] = base64.b64encode(data).decode("ascii")
    return out


def _json_script(element_id, value):
    # "<" can't appear in base64, but it can in a name's neighbor: escaped, no value can close the script early
    text = json.dumps(value, separators=(",", ":")).replace("<", "\\u003c")
    return '<script type="application/json" id="%s">%s</script>' % (element_id, text)


def packs_html(packs, index=True):
    """the art packs for the end of the page, as web/assets.js reads them. packs: {pack: {name: base64 WebP}}, in the
    order the page needs them, since each one opens as soon as it has arrived. "core" opens by itself.
    index=True puts a short list of every pack's names first, so the loader can tell a picture that is still on its way
    from one that doesn't exist."""
    home = {}
    for pack, pictures in packs.items():
        if not _NAME.fullmatch(pack) or pack == "index":
            raise ValueError("%r can't be a pack's name: letters, digits, - and _ only, and not \"index\"" % pack)
        for name in pictures:
            if not _NAME.fullmatch(name):
                raise ValueError("%r can't be a picture's name: letters, digits, - and _ only" % name)
            if name in home:
                raise ValueError("the picture %r is in two packs: %s and %s" % (name, home[name], pack))
            home[name] = pack
    out = ["<!-- Art packs: base64 picture data, one pack to a line, written by the build. Nothing below here is meant to be read or "
           "edited by hand. -->"]
    parts = ([("index", {p: list(d) for p, d in packs.items()})] if index else []) + list(packs.items())
    out += [_json_script("pack-" + p, d) for p, d in parts]   # the line break after each one tells the loader it is all there
    return "\n".join(out) + "\n"


def missing_pictures(page, packs):
    """names the page asks for in its markup or CSS that no pack has. Names a script makes up as it runs can't be seen
    here; the loader names those in the browser's console."""
    page = _COMMENT.sub(" ", page)
    asked = {_html.unescape(a or b) for a, b in re.findall(r"""(?<![\w-])data-a\s*=\s*(?:"([^"]*)"|'([^']*)')""", page)}
    asked |= set(re.findall(r"var\(\s*--a-([\w-]+)\s*[,)]", page))
    return sorted(n for n in asked if _NAME.fullmatch(n) and not any(n in d for d in packs.values()))


def write_page(path, page, limit=PAGE_LIMIT, strict=True):
    """write the finished page. Raises, and writes nothing, when it is larger than the limit or still points into assets/,
    in a script for example. strict=False lets such links through."""
    left = leftover_asset_refs(page) if strict else []
    if left:
        raise ValueError("the finished page still points to files it doesn't carry: " + ", ".join(left))
    data = page.encode("utf-8")
    if len(data) > limit:
        raise ValueError("the page is %.1f MB; the limit here is %.1f MB" % (len(data) / 1048576, limit / 1048576))
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


# ---------- shared blocks ----------
def drop_tail(text, marker, must_hold="", must_end=""):
    """cut text at the last occurrence of marker (the marker's own line break kept). must_hold: text the cut part must
    contain and the kept part must not; must_end: what the whole text must end with. Raises when the shape is not
    what the caller expects, so a changed shared file is never cut in the wrong place."""
    cut = text.rfind(marker)
    ok = cut > 0 and (not must_hold or (must_hold in text[cut:] and must_hold not in text[:cut])) and (not must_end or text.rstrip().endswith(must_end))
    if not ok:
        raise ValueError("drop_tail: %r was not found where expected: check the shared file" % marker)
    return text[:cut] + "\n"


def splice(text, marker_line, content):
    """replace the one line that is exactly marker_line with content (used to put a kit file back where it came from)"""
    lines = text.split("\n")
    if lines.count(marker_line) != 1:
        raise ValueError("splice: marker %r must appear once on a line of its own" % marker_line)
    i = lines.index(marker_line)
    return "\n".join(lines[:i]) + "\n" + _ends_line(content) + "\n".join(lines[i + 1:])


def holds_block(text, *parts):
    """True when text holds the kit file (for instance web/sun.js) word for word: a page that keeps its own copy of a
    shared block checks it this way instead of splicing it in"""
    return read_kit(*parts) in text
