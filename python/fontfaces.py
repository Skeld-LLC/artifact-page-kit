# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Write @font-face rules with the typefaces inlined as base64, so a page loads no fonts from outside.
Usage: python3 -I fontfaces.py <node_modules dir> <set> <out.css> [--sets <sets.json>]
The sets are in fonts/sets.json, which says what each one holds. A page with other typefaces keeps a file of its own in
the same shape and names it with --sets. The font files come from npm (Fontsource, SIL Open Font License), for example:
  npm i @fontsource/jost@5.3.1 @fontsource/playfair-display@5.3.1
Version 6 of Fontsource lays its files out another way, and this stops there (tried with 6.0.0).
Latin and Latin Extended only, each with its unicode-range, as Google Fonts serves them, so the type renders the same.
The license asks that every copy keeps the fonts' copyright lines: they go in a comment at the top. Leave it there."""
import argparse, base64, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SETS = os.path.join(os.path.dirname(HERE), "fonts", "sets.json")
SUBSETS = ("latin-ext", "latin")   # Google's order: the later rule wins where ranges overlap


def _json(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return json.load(f)


def _font_file(font, subset, style, weight):
    stem = font["package"].split("/")[1]
    middle = font.get("axis") or weight   # a variable font's file is named after its axis, a plain one's after its weight
    return "%s-%s-%s-%s.woff2" % (stem, subset, middle, style)


def font_css(node_modules, fonts):
    """the CSS for a list of fonts, as in sets.json: a comment with their license, then every rule on one line"""
    notes, rules = [], []
    for font in fonts:
        folder = os.path.join(node_modules, font["package"])
        with open(os.path.join(folder, "LICENSE"), encoding="utf-8") as f:
            licence = f.read()
        if font["copyright"] not in licence or "SIL Open Font License, Version 1.1" not in licence:
            raise ValueError("%s: its LICENSE file is not the one this set was written for. Read it, then correct the set" % font["package"])
        notes.append("   %s %s: %s." % (font["package"], _json(folder, "package.json")["version"], font["copyright"]))
        ranges = _json(folder, "unicode.json")
        for style, weight in font["faces"]:
            for subset in SUBSETS:
                with open(os.path.join(folder, "files", _font_file(font, subset, style, weight)), "rb") as f:
                    data = base64.b64encode(f.read()).decode("ascii")
                rules.append("@font-face{font-family:'%s';font-style:%s;font-weight:%s;font-display:swap;"
                             "src:url(data:font/woff2;base64,%s) format('woff2');unicode-range:%s}" % (font["family"], style, weight, data, ranges[subset]))
    return ("/* Typefaces, inlined as base64 on the one long line below, so the page loads nothing from outside.\n"
            "   Under the SIL Open Font License 1.1 (https://openfontlicense.org). Keep this notice with them.\n"
            + "\n".join(notes) + " */\n" + "".join(rules) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write @font-face rules with the typefaces inlined as base64.")
    ap.add_argument("node_modules")
    ap.add_argument("set")
    ap.add_argument("out")
    ap.add_argument("--sets", default=SETS, help="a file in the shape of fonts/sets.json (default: that one)")
    a = ap.parse_args(argv)
    sets = _json(a.sets)
    if a.set not in sets:
        sys.exit("fontfaces: no set called %r. There is: %s" % (a.set, ", ".join(sets)))
    try:
        css = font_css(a.node_modules, sets[a.set]["fonts"])
    except (OSError, ValueError) as e:
        sys.exit("fontfaces: %s" % e)
    with open(a.out, "w", encoding="utf-8", newline="") as f:
        f.write(css)
    print(a.out, len(css.encode("utf-8")), "bytes")


if __name__ == "__main__":
    main()
