# artifact-page-kit

Pieces for building a web page as one self-contained HTML file: the fonts, the pictures and the scripts are all inside
it. It is made for Claude artifacts, and the file it builds also opens by itself in a browser.

## What a Claude artifact is

An artifact is a web page that Claude makes or publishes for you and keeps at a link on claude.ai. You ask for a page in
a conversation, or hand Claude a finished HTML file and ask it to publish that. Only you can open it until you share it.

The page runs inside a frame in the Claude website or app, and that frame has rules an ordinary web page doesn't have.
Pictures from other sites don't load, a page can't start a download by itself, and `window.print()` can't be counted on.
In December 2026 we also saw the Claude iPhone app load only the page's `index.html`, so the fonts and pictures beside it
were missing there. A page that is one file has nothing beside it that could be missing. `docs/FIELD_NOTES.md` lists the limits we met and what
works instead.

## What is in it

| File | What it does |
|---|---|
| `web/assets.js` | Hands out pictures carried as base64 "art packs" at the end of the page: `<img data-a="name">`, CSS `var(--a-name, none)`. Each pack opens as soon as it has arrived. |
| `web/sun.js` | Sunrise, sunset and the sun's height wherever the device's clock says it is, or at a place the page names. No location permission. A block that sits inside a page's own script. |
| `web/printcopy.js` | Saves a printable copy of the page as a standalone HTML file, because `window.print()` can't be counted on inside a frame. It carries the pictures and what was typed or ticked. |
| `fonts/fonts.css` | Jost and Playfair Display as base64, Latin and Latin Extended (from Fontsource, SIL Open Font License). |
| `python/pagekit.py` | Build helpers: read the kit, join script files, turn picture links into names, write the art packs, check for missing pictures, write the page. |
| `python/fontfaces.py` | Makes such a fonts file from npm Fontsource packages, version 5.3.1. The sets are in `fonts/sets.json`; a page can keep its own. |
| `python/artplace.py` | Places a zip of pictures into a page that keeps them in its script (`var ART = {...}`), by file name. A page calls it from a few lines of its own. Needs Pillow. |
| `python/packart.py` | Packs `art/*.webp` into `art-N.json` side files, each small enough for Claude to read back from an artifact. |
| `python/pin.py` | Copies a kit into a page's repository, records what was copied, and checks that nobody changed it. Needs Git. |
| `docs/FIELD_NOTES.md` | What an artifact page can't do and what works instead. |
| `docs/DESIGN.md` | Why the kit works the way it does, what was tried and dropped, and its known limits. |
| `example/` | A small invented page built with every web piece. |

The top of each file says how to use it.

## What it does not do

- It is not a framework and has no command that starts a new page. A page's own short build script calls the helpers.
- It does not publish anything. You give the finished file to Claude, or open it yourself.
- `pagekit.py` and `packart.py` take WebP pictures only and stop on a picture of another type. `artplace.py` is the one
  piece that reads PNG and JPEG and turns them into WebP.
- It fetches no fonts and no pictures, neither when the page is built nor when it runs.
- It does not save data. Artifacts have a database for that.
- Its tests run in Chrome. This version was not tried in Safari, Firefox, the Claude iPhone app or on a real printer.

## Try the example

    git clone --branch 0.3.1 https://github.com/Skeld-LLC/artifact-page-kit /tmp/page-kit
    python3 -I /tmp/page-kit/example/build.py

Then open `/tmp/page-kit/example/out/index.html` in a browser. The button that saves a copy to print shows only inside
Claude, where files can be saved. The build needs Python 3 and nothing else.

## Install it in a page

A page keeps its own copy of the kit, and its build reads the files from there. In the page's folder:

    python3 -I /tmp/page-kit/python/pin.py copy /tmp/page-kit vendor/skeld

This makes `vendor/skeld/artifact-page-kit/` and `vendor/skeld/VERSIONS.json`, which records the version, the commit and
the sha256 of every file.

`python3 -I vendor/skeld/artifact-page-kit/python/pin.py check vendor/skeld` says whether anything in there was changed
since. It belongs in the page's own checks. A page that keeps its own copy of the sun block adds
`--holds artifact-page-kit/web/sun.js=src/env.js`.

## A page of your own

Say the page's folder also holds a picture, `assets/hills.webp` (take the one in the kit's `example/assets`), and these
three files.

`page.html`:

```html
<h1>Hello</h1>
<img src="assets/hills.webp" alt="Hills" width="700">
```

`page.css`:

```css
body { font: 18px/1.5 Jost, sans-serif; }
h1 { font-family: "Playfair Display", serif; }
```

`build.py`:

```python
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendor/skeld/artifact-page-kit/python"))
import pagekit


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


css, shell, _, _ = pagekit.rewrite_asset_refs(read("page.css"), read("page.html"))
packs = {"core": pagekit.read_pictures(os.path.join(HERE, "assets"))}
page = "".join([
    '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n',
    '<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>Hello</title>\n',
    "<!-- Holds scripts of github.com/Skeld-LLC/artifact-page-kit, under the Mozilla Public License 2.0 (https://mozilla.org/MPL/2.0/) -->\n",
    "<style>\n", pagekit.read_kit("fonts", "fonts.css"), css, "</style>\n</head>\n<body>\n", shell,
    "<script>\n", pagekit.read_kit("web", "assets.js"), "</script>\n",
    pagekit.packs_html(packs), "</body>\n</html>\n"])
missing = pagekit.missing_pictures(page, packs)
if missing:
    sys.exit("no picture for: " + ", ".join(missing))
print(pagekit.write_page(os.path.join(HERE, "index.html"), page), "bytes")
```

`python3 -I build.py` writes `index.html`, one file with the fonts and the picture inside. `example/build.py` shows a whole
build, with the sun, the printable copy and the page's own scripts.

Run build tools as `python3 -I`. It leaves the script's own folder off the import path, which is why the build adds
`<kit>/python` to `sys.path` before `import pagekit`.

## Good to know

- **Pictures.** Put what the first screen needs in the pack called `core`, and list the packs in the order they are
  needed. A picture in any other pack stays blank until the page asks for its pack with `Assets.ready`. In CSS keep the
  `none` in `var(--a-name, none)`.
- **The sun.** A time zone is all the clock knows, so everyone on Pacific time in the United States gets Los Angeles. A
  page made for people in another city says so with `setSunPlaces`, and a page that knows where someone is today passes the
  place to `sunDay`. Times are always in the device's own clock. The tests hold them to within 6 minutes of times worked out separately, for six
  places on three days of 2026.
- **Printed copies** put dark words on white. A bar, a dot or a picture made with a CSS background prints only where the
  page sets `print-color-adjust: exact`. Drawings on a canvas and SVG icons keep their colors, so pale ones stay pale on
  paper. With `ink: false` the page's own print rules apply. Leave out any see-through layer over words there: Chrome
  prints white in its place.
- **`write_page` stops on anything that reads like a link into `assets/`,** so words such as "assets/README.md" on the page
  stop it too. It names what it found; pass `strict=False` when they are only words.
- **Numbers in Playfair Display** are old-style: they rise and dip like small letters. For times, prices and tables add
  `font-variant-numeric: lining-nums`.
- **Slanted Jost is faked** by the browser, because the kit carries only the upright cut. Use Playfair Display's italic.
- **Arrows, ticks and stars** (→ ✓ ★) are not in the kit's fonts file, so each device draws its own. Use an SVG icon where the
  look matters.
- **Other fonts.** Install the version of Fontsource that `python/fontfaces.py` names. It stops on version 6 with a
  message about the LICENSE file. That version also leaves out a file the tool needs, so install 5.3.1.

## Moving to a new version

1. Read CHANGELOG.md from the version you have to the one you want, "Breaking" first.
2. Clone the new version and run `pin.py copy` again. It stops if someone changed the old copy by hand.
3. If the page holds the sun block in its own file, replace that block with the new `web/sun.js`.
4. Build, run the page's own tests, and look at the page on a phone and as a printed copy.

A published version never changes: its tag stays where it is.

## Tests

    pip install -r tests/requirements.txt
    python3 -m unittest discover -s tests

They need Python 3 (tried with 3.13), Node, Git, and Google Chrome or Chromium. Chrome is found in the usual places on a
Mac and on Linux; set `CHROME` to its path if it lives elsewhere. Without a browser those tests are skipped and say so;
`KIT_STRICT=1` makes that a failure, as `.github/workflows/test.yml` does. `tests/golden.json` holds the sha256 of every
file a page embeds whole, so none of them changes by accident.

`python3 -I scripts/make_sun_places.py` writes the sun's table of places again after a change in `data/`.

CHANGELOG.md says what changed in each version.

## License

Copyright Skeld LLC.

This package is under the Mozilla Public License 2.0. The full text is in `LICENSE`.

Some files carry no license notice at their top, and `LICENSE` covers them all the same: `web/assets.js`, `web/sun.js` and
`web/printcopy.js`, which go into a page as they are and whose sums are in `tests/golden.json`, the JSON files, the
example's HTML and pictures, and the documents. A page you build holds the kit's scripts. Those stay under the Mozilla
Public License, which asks that people who get them are told so and where to find the license, as the comment in the build
script above does. The rest of the page is yours.

Claude is a product of Anthropic. Anthropic did not make or check this package.

Other people's work in this package is under its own terms, not under the Mozilla Public License:

- **Fonts.** `fonts/fonts.css` holds Jost and Playfair Display, under the SIL Open Font License 1.1. Their copyright lines
  and the full license are in `docs/licenses/OFL-1.1.txt`. The comment at the top of `fonts/fonts.css` has to stay with the
  fonts, in a built page too. "Playfair Display" is a Reserved Font Name: a changed version of that font may not use it
  without its authors' written permission.
- **Time zones.** `data/tzdata/zone.tab` and `data/tzdata/backward` are from the IANA time zone database, version 2026f,
  which is in the public domain. The table of places in `web/sun.js` is made from them.

`NOTICE` has the details.
