# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""web/sun.js against sunrise and sunset times worked out separately (the astral library, for 2026), and its table of
places. Needs node."""
import json, os, subprocess, sys, unittest
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KIT, "python"))
import pagekit

TIMES = [
    ("America/Los_Angeles", (2026, 3, 21), "6:55", "19:05"),
    ("America/Los_Angeles", (2026, 6, 21), "5:42", "20:07"),
    ("America/Los_Angeles", (2026, 12, 21), "6:54", "16:47"),
    ("Asia/Kuala_Lumpur", (2026, 3, 21), "7:17", "19:23"),
    ("Asia/Kuala_Lumpur", (2026, 6, 21), "7:05", "19:23"),
    ("Asia/Kuala_Lumpur", (2026, 12, 21), "7:13", "19:09"),
    ("America/Punta_Arenas", (2026, 3, 21), "7:47", "19:53"),
    ("America/Punta_Arenas", (2026, 6, 21), "9:59", "17:31"),
    ("America/Punta_Arenas", (2026, 12, 21), "5:13", "22:10"),
    ("Europe/London", (2026, 3, 21), "6:01", "18:14"),
    ("Europe/London", (2026, 6, 21), "4:43", "21:21"),
    ("Europe/London", (2026, 12, 21), "8:04", "15:53"),
    ("Pacific/Kiritimati", (2026, 3, 21), "6:33", "18:39"),
    ("Pacific/Kiritimati", (2026, 6, 21), "6:24", "18:37"),
    ("Pacific/Kiritimati", (2026, 12, 21), "6:26", "18:27"),
    ("Australia/Sydney", (2026, 3, 21), "6:58", "19:05"),
    ("Australia/Sydney", (2026, 6, 21), "7:00", "16:53"),
    ("Australia/Sydney", (2026, 12, 21), "5:40", "20:05"),
]


def minutes(clock):
    h, m = clock.split(":")
    return int(h) * 60 + int(m)


class Sun(unittest.TestCase):
    def js(self, tz, code, before=""):
        """what `return ...` in code gives, with sun.js around it and the device in the zone tz"""
        whole = before + "\nconsole.log(JSON.stringify((function () {\n\"use strict\";\n" + pagekit.read_kit("web", "sun.js") + code + "\n})()));"
        r = subprocess.run(["node", "-e", whole], capture_output=True, text=True, env=dict(os.environ, TZ=tz))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def near(self, got, rise, sets, what):
        for hours, want in zip(got, (rise, sets)):
            self.assertLess(abs(hours * 60 - minutes(want)), 6, "%s: got %.2f h, expected %s" % (what, hours, want))

    def test_times_around_the_world(self):
        for tz, (y, m, d), rise, sets in TIMES:
            got = self.js(tz, "var s = sunDay(new Date(%d, %d, %d, 9)); return [s.rise, s.set];" % (y, m - 1, d))
            self.near(got, rise, sets, "%s %d-%d" % (tz, m, d))

    def test_same_answer_all_day(self):
        """in summer time the first hour after midnight used to count as the day before"""
        a, b, c = self.js("Europe/London", "return [0, 12, 23].map(function (h) { return sunDay(new Date(2026, 5, 1, h, 20)).set; });")
        self.assertEqual((a, c), (b, b))

    def test_a_page_names_its_own_city(self):
        for how in ('setSunPlaces({ "America/Los_Angeles": [47.61, -122.33] }); var s = sunDay(new Date(2026, 5, 21));', "var s = sunDay(new Date(2026, 5, 21), { lat: 47.61, lon: -122.33 });"):
            self.near(self.js("America/Los_Angeles", how + " return [s.rise, s.set];"), "5:12", "21:11", "Seattle")

    def test_every_zone_a_device_reports_has_a_place(self):
        self.assertEqual(self.js("UTC", 'return Intl.supportedValuesOf("timeZone").filter(function (z) { return !listedPlace(z); });'), [])

    def test_a_zone_nobody_listed(self):
        """an unknown name falls back to the clock: right longitude, and the right half of the world"""
        rename = 'var real = Intl.DateTimeFormat; Intl.DateTimeFormat = function () { return { resolvedOptions: function () { return { timeZone: "Mars/Base" }; } }; };'
        north, south = (self.js(tz, "return place();", rename) for tz in ("America/New_York", "Australia/Sydney"))
        self.assertEqual((north, south), ({"lat": 40, "lon": -75}, {"lat": -35, "lon": 150}))
        self.assertEqual(self.js("UTC", 'return ["", "__proto__", "constructor/x", "Europe/", "Europe/Lond"].map(listedPlace);'), [None] * 5)

    def test_midnight_sun_and_polar_night(self):
        got = self.js("Arctic/Longyearbyen", "return [5, 11].map(function (m) { var s = sunDay(new Date(2026, m, 21)); return Math.round(s.set - s.rise); });")
        self.assertEqual(got, [24, 0])

    def test_table_is_up_to_date(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(KIT, "scripts", "make_sun_places.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
