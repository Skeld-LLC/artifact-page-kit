# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Build the example: one HTML file with its type, pictures and scripts inside, made with every web piece of the kit.
Usage: python3 -I example/build.py [out.html]    (default: example/out/index.html)
A page of your own keeps the kit under vendor/ and points KIT there. Everything in example/ is invented."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(KIT, "python"))
import pagekit


def read(name):
    with open(os.path.join(HERE, "src", name), encoding="utf-8") as f:
        return f.read()


def build(out):
    pictures = pagekit.read_pictures(os.path.join(HERE, "assets"))
    # what the first screen needs goes in "core"; the wide view waits its turn in a pack of its own
    packs = {"core": {n: pictures[n] for n in ("compass-mark", "paper_grain")}, "scene": {"hills": pictures["hills"]}}
    css, shell, _, _ = pagekit.rewrite_asset_refs(read("page.css"), read("page.html"))
    scripts = [pagekit.read_kit("web", "assets.js"),
               'var Sun = (function () {\n"use strict";\n' + pagekit.read_kit("web", "sun.js") + "return { day: sunDay, setPlaces: setSunPlaces };\n})();",
               pagekit.read_kit("web", "printcopy.js"),
               pagekit.join_feature_files(os.path.join(HERE, "src", "app"))]
    page = ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            "<title>The hut book</title>\n<!-- Holds scripts of github.com/Skeld-LLC/artifact-page-kit, under the Mozilla Public License 2.0 (https://mozilla.org/MPL/2.0/) -->\n<style>\n" + pagekit.read_kit("fonts", "fonts.css") + css + "</style>\n</head>\n<body>\n" + shell
            + "".join("<script>\n%s\n</script>\n" % s for s in scripts) + pagekit.packs_html(packs) + "</body>\n</html>\n")
    missing = pagekit.missing_pictures(page, packs)
    if missing:
        sys.exit("the page asks for pictures no pack has: " + ", ".join(missing))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    return pagekit.write_page(out, page)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out", "index.html")
    print(target, build(target), "bytes")
