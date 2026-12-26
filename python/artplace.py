# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Place a designer's pictures into a one-file page, by file name.

For a page that keeps its pictures in its own script as `var ART = {name: "data:image/webp;base64,...", ...};` and its
icons as `var ICONS = {name: "<path .../>", ...};`. New ones come out of the designer's zip files. Everything already
placed is kept. A page calls this from a small script of its own:

    import sys; sys.path.insert(0, "vendor/skeld/artifact-page-kit/python")
    import artplace
    artplace.main(
        page="index.html",                       # unless --page names another
        masks={"logo": 512},                     # one ink on a clear background, which the page tints. Longest side, px
        backdrops={"sky_night": 1536},           # full pictures. Width, px
        quality=82,                              # for backdrops: lossy WebP, or lossless when that is smaller
        icon_svgs={"mark.svg": "mark"},          # file name: icon name
        want={"logo", "sky_night"},              # what the page needs, for the "still to come" line
        after=None)                              # after(name, art, notes), called after each picture is placed, for a
                                                 # page with a rule of its own (say, dropping a picture cut from this one)

Usage: python3 -I tools/placeart.py <zip> [more zips] [--page index.html] [--skip name,name]
The zips are read in memory. The page is written once, at the end, and only when something was placed. Anything that
can't be done safely stops the run and leaves the page as it was."""
import argparse, base64, io, json, os, pathlib, re, shutil, sys, zipfile
import xml.etree.ElementTree as ET
from PIL import Image, ImageCms, ImageOps

PICTURES = (".png", ".webp", ".jpg", ".jpeg")

# ---------- the page's `var NAME = {...}` ----------
_STRING = r'"[^"\\\n]*(?:\\.[^"\\\n]*)*"|\'[^\'\\\n]*(?:\\.[^\'\\\n]*)*\''
_ENTRY = re.compile(r"\s*(?:([A-Za-z_$][\w$]*)|(%s))\s*:\s*(%s)\s*(,|(?=\}))" % (_STRING, _STRING))
_IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def _js_string(token):
    def one(m):
        c = m[1]
        return chr(int(c[1:], 16)) if len(c) > 1 else _ESCAPES.get(c, c)
    text = re.sub(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", one, token[1:-1])
    return text.encode("utf-16", "surrogatepass").decode("utf-16")


def read_object(page, name):
    """({key: string}, start, end) of the page's `var name = {...}`, where page[start:end] is the braces and what is
    between them. None when the page has no such line. Raises on anything but plain names and strings, so an entry is
    never lost because it was written another way."""
    found = list(re.finditer(r"^[ \t]*(?:var|let|const)[ \t]+%s[ \t]*=[ \t]*(?=\{)" % re.escape(name), page, re.M))
    if not found:
        return None
    if len(found) > 1:
        raise ValueError("the page has %d lines that set %s" % (len(found), name))
    start = found[0].end()
    at, out = start + 1, {}
    while True:
        end = re.compile(r"\s*\}").match(page, at)
        if end:
            return out, start, end.end()
        m = _ENTRY.match(page, at)
        if not m:
            raise ValueError("can't read %s in the page near: %s" % (name, page[at:at + 60].strip()))
        out[m[1] or _js_string(m[2])] = _js_string(m[3])
        at = m.end()


def _quoted(text):
    return json.dumps(text).replace("<", "\\u003c")   # so no value can close the page's script


def art_object(art):
    """the braces of `var ART = {...}` again, for a page's own script that changes one picture"""
    return "{" + ", ".join("%s: %s" % (k if _IDENTIFIER.fullmatch(k) else _quoted(k), _quoted(v)) for k, v in sorted(art.items())) + "}"


# ---------- icons ----------
SVG_NS = "{http://www.w3.org/2000/svg}"
SHAPES = {"path", "circle", "ellipse", "rect", "line", "polyline", "polygon"}
GEOMETRY = {"d", "cx", "cy", "r", "rx", "ry", "x", "y", "width", "height", "x1", "y1", "x2", "y2", "points", "transform"}
PAINT = {"fill", "stroke", "color", "opacity", "fill-opacity", "stroke-opacity", "fill-rule", "clip-rule", "stroke-width",
         "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset", "vector-effect",
         "display", "visibility"}
NOTES = {"title", "desc", "metadata"}           # words about the drawing
LABELS = re.compile(r"id|class|role|(aria|data)-.*")   # nothing to draw. A class matters only with a <style>, which stops the run


def _number(v):
    return ("%.4f" % v).rstrip("0").rstrip(".")


def svg_inner(text, label):
    """the inside of an SVG for a 24 by 24 icon: plain shapes and groups with plain attributes. Paint set on the <svg>
    itself, and a drawing area of another size, move to a group around the shapes. A color the file doesn't set comes
    from the page. Anything else that would draw or run stops the import."""
    def stop(what):
        raise ValueError("%s: %s is not allowed. Export it as plain shapes" % (label, what))

    if re.search(r"<!ENTITY", text, re.I):
        stop("an entity")
    try:
        root = ET.fromstring(text.lstrip("\ufeff \t\r\n"))
    except ET.ParseError as e:
        raise ValueError("%s: not a readable SVG (%s)" % (label, e))

    def local(tag):   # None: another program's own notes, such as Inkscape's
        if tag.startswith(SVG_NS):
            return tag[len(SVG_NS):]
        return None if tag.startswith("{") else tag

    def attributes(el, allowed, ignored=()):
        plain, styled = {}, {}
        for k, v in el.attrib.items():
            if k.endswith("}href"):
                stop("a link")
            if k.startswith("{") or k in ignored or LABELS.fullmatch(k):
                continue
            if k == "style":
                for rule in filter(str.strip, v.split(";")):
                    p, _, pv = rule.partition(":")
                    p = p.strip()
                    if p.startswith("-"):   # one browser's or program's own
                        continue
                    if p not in PAINT:
                        stop('the style "%s"' % rule.strip())
                    styled[p] = pv
            elif k in allowed:
                plain[k] = v
            else:
                stop('the attribute %s="%s"' % (k, v))
        plain.update(styled)   # a style beats the attribute of the same name
        for k, v in plain.items():
            plain[k] = v = " ".join(v.split())
            if not re.fullmatch(r"[A-Za-z0-9 .,#%()+-]*", v) or "url" in v.lower():
                stop('%s="%s"' % (k, v))
        return plain

    def tag(name, attrs, inner=None):
        words = name + "".join(' %s="%s"' % kv for kv in attrs.items())
        return "<%s/>" % words if inner is None else "<%s>%s</%s>" % (words, inner, name)

    def shapes(parent):
        out = ""
        for el in parent:
            name = local(el.tag) if isinstance(el.tag, str) else None
            if name is None or name in NOTES or (name == "defs" and not len(el)):
                continue
            if name == "g":
                attrs, inner = attributes(el, PAINT | {"transform"}), shapes(el)
                out += tag("g", attrs, inner) if attrs and inner else inner
            elif name in SHAPES:
                attrs = attributes(el, GEOMETRY | PAINT)
                if any(isinstance(c.tag, str) and local(c.tag) not in NOTES | {None} for c in el):
                    stop("something inside a <%s>" % name)
                if attrs:
                    out += tag(name, attrs)
            else:
                stop("<%s>" % name)
        return out

    if local(root.tag) != "svg":
        raise ValueError("%s: not an SVG" % label)
    around = attributes(root, PAINT, {"viewBox", "width", "height", "x", "y", "version", "baseProfile", "preserveAspectRatio"})
    box = [float(n) for n in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", root.get("viewBox", ""))]
    if len(box) != 4:
        size = [re.fullmatch(r"\s*(\d*\.?\d+)(px)?\s*", root.get(k, "")) for k in ("width", "height")]
        box = [0, 0, float(size[0][1]), float(size[1][1])] if all(size) else [0, 0, 24, 24]
    x, y, w, h = box
    if w <= 0 or h <= 0:
        stop("an empty drawing area")
    if (x, y, w, h) != (0, 0, 24, 24):
        s = 24 / max(w, h)
        around["transform"] = "translate(%s %s) scale(%s)" % (_number((24 - w * s) / 2 - x * s), _number((24 - h * s) / 2 - y * s), _number(s))
    inner = shapes(root)
    if not inner:
        raise ValueError("%s: there is nothing drawn in it" % label)
    return tag("g", around, inner) if around else inner


# ---------- pictures ----------
def _see_through(im):
    return ("A" in im.getbands() or "transparency" in im.info) and im.convert("RGBA").getchannel("A").getextrema()[0] < 255


def _true_colours(im, label, warn):
    """the picture in sRGB, the colors browsers assume when a picture carries no profile (ours don't)"""
    icc = im.info.get("icc_profile")
    mode = "RGBA" if _see_through(im) else "RGB"
    if icc:
        try:
            profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            space = profile.profile.xcolor_space.strip()
            if space in ("RGB", "CMYK") and "srgb" not in ImageCms.getProfileDescription(profile).lower():
                im = im.convert(mode) if space == "RGB" else im
                return ImageCms.profileToProfile(im, profile, ImageCms.createProfile("sRGB"), outputMode=mode)
        except (ImageCms.PyCMSError, OSError) as e:
            warn("%s has a colour profile that can't be read (%s), so its colours may shift" % (label, e))
    return im.convert(mode)


def _webp(im, **how):
    b = io.BytesIO()
    im.save(b, "WEBP", method=6, **how)
    return b.getvalue()


def _open(raw):
    im = Image.open(io.BytesIO(raw))
    im.load()
    return im, ImageOps.exif_transpose(im)   # phones and cameras store a turned photo as a note beside it


def make_mask(raw, longest, label, warn):
    """(WebP bytes, size). Only the shape matters: the page gives it its color"""
    im, turned = _open(raw)
    if not _see_through(im):
        warn("%s has no transparency, so the page would show it as a solid block. Export it with a transparent background" % label)
    if im.format == "WEBP" and max(im.size) <= longest and not any(im.info.get(k) for k in ("exif", "xmp", "icc_profile")):
        return raw, im.size
    im = turned.convert("RGBA")
    im.thumbnail((longest, longest), Image.LANCZOS)
    return _webp(im, lossless=True), im.size


def make_backdrop(raw, width, quality, label, warn):
    im = _true_colours(_open(raw)[1], label, warn)
    if im.mode == "RGBA":
        warn("%s is see-through in places, so the page's own colour will show there" % label)
    if im.width < width:
        warn("%s is %d px wide and the page wants %d, so it may look soft. It is placed at its own size" % (label, im.width, width))
    elif im.width > width:
        im = im.resize((width, max(1, round(im.height * width / im.width))), Image.LANCZOS)
    return min(_webp(im, quality=quality), _webp(im, lossless=True), key=len), im.size


# ---------- the run ----------
def _by_lower(names, what):
    out = {}
    for name in names:
        if name.lower() in out:
            raise ValueError("%s has %s twice (capitals don't count)" % (what, name))
        out[name.lower()] = name
    return out


def place(page, zips, *, masks=None, backdrops=None, icon_svgs=None, quality=82, after=None, skip=(), warn=print):
    """(new page text, names placed, notes) for the page's text. Changes no files."""
    masks, backdrops, icon_svgs = masks or {}, backdrops or {}, icon_svgs or {}
    if not (masks or backdrops or icon_svgs):
        raise ValueError("artplace was given no pictures to look for. A page passes its names and sizes: "
                         "artplace.main(masks=..., backdrops=..., icon_svgs=...)")
    kinds = _by_lower([*masks, *backdrops], "the page's list of pictures")
    svgs = {k.lower(): v for k, v in icon_svgs.items()}
    skip = {s.strip().lower() for s in skip}
    found = read_object(page, "ART")
    if not found:
        raise ValueError("the page has no `var ART = {...}` line")
    art, new_icons, placed, notes = found[0], {}, [], []
    for z in zips:
        seen = {}
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                p = pathlib.PurePosixPath(n)
                stem, ext, file = p.stem.lower(), p.suffix.lower(), p.name.lower()
                if n.endswith("/") or n.startswith("__MACOSX/") or file.startswith("."):
                    continue
                icon = svgs.get(file)
                if icon is None and not (ext in PICTURES and stem in kinds):
                    continue
                if stem in skip or file in skip:
                    notes.append("skipped " + p.name)
                    continue
                raw, key = zf.read(n), file if icon else stem
                if key in seen:
                    if seen[key][1] == raw:
                        continue
                    raise ValueError("%s has two different files for %s: %s and %s. Remove one, or name it in --skip" % (os.path.basename(str(z)), icon or kinds[stem], seen[key][0], n))
                seen[key] = (n, raw)
                if icon:
                    new_icons[icon] = svg_inner(raw.decode("utf-8-sig"), p.name)
                    placed.append(icon)
                    notes.append("%s -> ICONS" % p.name)
                    continue
                name = kinds[stem]
                try:
                    data, size = make_mask(raw, masks[name], n, warn) if name in masks else make_backdrop(raw, backdrops[name], quality, n, warn)
                except (OSError, Image.DecompressionBombError) as e:
                    raise ValueError("%s can't be read as a picture (%s)" % (n, e))
                art[name] = "data:image/webp;base64," + base64.b64encode(data).decode("ascii")
                placed.append(name)
                if after:
                    after(name, art, notes)
                notes.append("%s %dx%d %d KB" % (name, size[0], size[1], len(data) // 1024))
    if any(name in kinds.values() for name in placed):
        page = page[:found[1]] + art_object(art) + page[found[2]:]
    if new_icons:
        icons = read_object(page, "ICONS")
        if not icons:
            raise ValueError("the page has no `var ICONS = {...}` line")
        icons[0].update(new_icons)
        page = page[:icons[1]] + json.dumps(icons[0], separators=(",", ":")).replace("<", "\\u003c") + page[icons[2]:]
    return page, placed, notes


def _write(path, data):
    """whole or not at all: a run that is cut off leaves the old page"""
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    shutil.copymode(path, part)
    os.replace(part, path)


def main(argv=None, *, page="index.html", want=(), **settings):
    ap = argparse.ArgumentParser(description="Place a designer's pictures into the page, by file name.")
    ap.add_argument("zips", nargs="+", metavar="zip")
    ap.add_argument("--page", default=page, help="the page to change (default: %(default)s)")
    ap.add_argument("--skip", default="", help="names to leave out, with commas between")
    a = ap.parse_args(argv)
    path = pathlib.Path(a.page).resolve()   # through a link, to the file itself
    try:
        old = path.read_bytes().decode("utf-8")   # bytes, so the page keeps its own line endings
        new, placed, notes = place(old, a.zips, skip=filter(None, a.skip.split(",")), warn=lambda s: print("  warning: %s." % s), **settings)
        art = read_object(new, "ART")[0]
    except (OSError, UnicodeDecodeError, ValueError, zipfile.BadZipFile) as e:
        sys.exit("Stopped, and the page is unchanged. %s" % e)
    data = new.encode("utf-8")
    if placed:
        _write(path, data)
    print("\n".join(notes) or "nothing in the zip matched a known name")
    print("still to come:", ", ".join(sorted(set(want) - set(art))) or "nothing", "| page is now", len(data) // 1024, "KB")
