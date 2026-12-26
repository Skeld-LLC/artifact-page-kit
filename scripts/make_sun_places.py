# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Write the PLACES table in web/sun.js: one place for every time zone a device can report.
Usage: python3 -I scripts/make_sun_places.py [--check]    (--check changes nothing; it fails when the table is out of date)

Two sources, both in data/:
- tzdata/zone.tab and tzdata/backward, from the IANA time zone database (public domain; the version is in
  tzdata/VERSION). zone.tab gives one place for each zone. backward gives the old names some devices still report.
- sun_cities.json: our own coordinates for about 100 zone names. Most put the zone's city at its center, and three name
  another city (Asia/Kolkata is Delhi, for example). These win.
After a change here, web/sun.js is a new version: update tests/golden.json on purpose."""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = "  /* PLACES: written by scripts/make_sun_places.py", "  /* end of PLACES */\n"


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def angle(text, degree_digits):
    digits = text[1:]
    value = int(digits[:degree_digits]) + int(digits[degree_digits:degree_digits + 2]) / 60 + int(digits[degree_digits + 2:] or 0) / 3600
    return round(-value if text[0] == "-" else value, 2)


def places():
    out = {}
    for line in read("data", "tzdata", "zone.tab").splitlines():
        if line and not line.startswith("#"):
            _, coord, zone = line.split("\t")[:3]
            lat, lon = re.match(r"([+-]\d+)([+-]\d+)$", coord).groups()
            out[zone] = (angle(lat, 2), angle(lon, 3))
    cities = {k: tuple(v) for k, v in json.loads(read("data", "sun_cities.json")).items()}
    known = {**out, **cities}
    for line in read("data", "tzdata", "backward").splitlines():
        if not line.startswith("Link"):
            continue
        body, _, note = line.partition("#")
        _, target, alias = body.split()[:3]
        nearer = note.strip()[1:].strip() if note.strip().startswith("=") else ""   # "#= Zone" names a nearer zone
        for zone in (nearer, target):
            if zone in known:
                out.setdefault(alias, known[zone])
                break
    out.update(cities)
    return out


def table():
    areas = {}
    for zone, (lat, lon) in sorted(places().items()):
        area, _, rest = zone.rpartition("/") if zone.count("/") == 0 else (zone.split("/")[0], "/", zone.split("/", 1)[1])
        areas.setdefault(area, []).append("%s %g %g" % (rest, lat, lon))
    rows = ",\n".join('    "%s": "%s"' % (a, ",".join(z)) for a, z in areas.items())
    head = START + " from the IANA time zone database (%s, public domain) and a few\n     nearer cities. Zone, degrees north, degrees east. \"\" holds the names without a slash. */\n" % read("data", "tzdata", "VERSION").strip()
    return head + "  var PLACES = {\n" + rows + "\n  };\n" + END


def main():
    path = os.path.join(ROOT, "web", "sun.js")
    old = read("web", "sun.js")
    a, b = old.index(START), old.index(END) + len(END)
    new = old[:a] + table() + old[b:]
    if "--check" in sys.argv:
        sys.exit(0 if new == old else "web/sun.js: the PLACES table is out of date. Run scripts/make_sun_places.py")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    print("%d zones, %d bytes" % (len(places()), len(table())))


if __name__ == "__main__":
    main()
