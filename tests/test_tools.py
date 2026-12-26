# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""packart.py, fontfaces.py and pin.py, run the way a page runs them. pin.py needs git."""
import base64, io, json, os, re, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KIT, "python"))
import fontfaces, packart, pagekit


class Tool(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def write(self, name, data):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def run_tool(self, tool, *args):
        """in isolated mode, from somewhere else, as the pages' own instructions say"""
        return subprocess.run([sys.executable, "-I", os.path.join(KIT, "python", tool), *args], capture_output=True, text=True, cwd=self.dir)


class PackArt(Tool):
    def picture(self, name, size=900):
        return self.write("art/" + name, b"RIFF\x00\x00\x00\x00WEBP" + b"x" * (size - 12))

    def pack(self, limit=2500):
        out = os.path.join(self.dir, "out")
        with redirect_stdout(io.StringIO()):
            packart.pack(os.path.join(self.dir, "art"), out, limit)
        packs = {}
        for f in sorted(os.listdir(out)):
            if f.endswith(".json"):
                with open(os.path.join(out, f)) as j:
                    packs[f] = json.load(j)
        return packs

    def test_split(self):
        for i in range(5):
            self.picture("p%d.webp" % i)
        self.write("out/art-9.json", "{}")
        self.write("out/art-notes.json", "{}")
        packs = self.pack()
        self.assertEqual({f: list(p) for f, p in packs.items()}, {"art-1.json": ["p0", "p1"], "art-2.json": ["p2", "p3"], "art-3.json": ["p4"], "art-notes.json": []})
        self.assertEqual(len(base64.b64decode(packs["art-3.json"]["p4"])), 900)

    def test_stops_before_touching_the_old_files(self):
        self.picture("a.webp")
        self.write("out/art-1.json", '{"old": ""}')
        for name, limit, why in (("wide.webp", 2500, r"too large.*wide \(0.0 million\)"), ("photo.png", 1e9, "photo.png")):
            path = self.picture(name, 3000)
            with self.subTest(name), self.assertRaisesRegex(ValueError, why):
                self.pack(limit)
            os.remove(path)
            with open(os.path.join(self.dir, "out", "art-1.json")) as f:
                self.assertEqual(f.read(), '{"old": ""}')

    def test_the_command(self):
        self.picture("a.webp", 12)
        r = self.run_tool("packart.py", self.dir, os.path.join(self.dir, "out"))
        self.assertEqual((r.returncode, r.stdout.split()[:2]), (0, ["art-1.json", "1"]), r.stderr)
        r = self.run_tool("packart.py", os.path.join(self.dir, "nowhere"), "out")
        self.assertEqual((r.returncode, r.stderr[:9]), (1, "packart: "))


class Fonts(Tool):
    def test_the_shipped_file(self):
        css = pagekit.read_kit("fonts", "fonts.css")
        faces = re.findall(r"@font-face\{font-family:'([^']+)';font-style:(\w+);font-weight:(\d+);font-display:swap;src:url\(data:font/woff2;base64,([^)]+)\) format\('woff2'\);unicode-range:[^}]+\}", css)
        self.assertEqual(sorted({f[:3] for f in faces}), sorted([("Jost", "normal", w) for w in ("400", "500", "600", "700")] + [("Playfair Display", s, w) for s in ("normal", "italic") for w in ("500", "600")]))
        self.assertEqual(len(faces), 16)
        for f in faces:
            self.assertEqual(base64.b64decode(f[3], validate=True)[:4], b"wOF2")
        with open(fontfaces.SETS, encoding="utf-8") as f:
            for font in json.load(f)["jost-playfair"]["fonts"]:
                self.assertIn(font["copyright"], css.split("*/")[0])   # the license asks for these

    def test_a_set_of_ones_own(self):
        notice = "Copyright 2026 Nobody (https://font.example)"
        for name, data in (("LICENSE", notice + "\nThis Font Software is licensed under the SIL Open Font License, Version 1.1.\n"), ("package.json", '{"version": "1.2.3"}'), ("unicode.json", '{"latin": "U+0-FF", "latin-ext": "U+100"}'),
                           ("files/toy-latin-400-normal.woff2", b"one"), ("files/toy-latin-ext-400-normal.woff2", b"two")):
            self.write("nm/@x/toy/" + name, data)
        font = {"family": "Toy", "package": "@x/toy", "copyright": notice, "faces": [["normal", 400]]}
        sets = self.write("sets.json", json.dumps({"toy": {"fonts": [font]}, "wrong": {"fonts": [{**font, "copyright": "Copyright Somebody Else"}]}}))
        r = self.run_tool("fontfaces.py", "nm", "toy", "out.css", "--sets", sets)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.dir, "out.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn("@x/toy 1.2.3: " + notice, css)
        self.assertEqual(css.splitlines()[-1], "".join("@font-face{font-family:'Toy';font-style:normal;font-weight:400;font-display:swap;src:url(data:font/woff2;base64,%s) format('woff2');unicode-range:%s}" % x for x in (("dHdv", "U+100"), ("b25l", "U+0-FF"))))
        for name, why in (("wrong", "LICENSE file"), ("nope", "There is: toy, wrong")):
            r = self.run_tool("fontfaces.py", "nm", name, "no.css", "--sets", sets)
            self.assertEqual((r.returncode, why in r.stderr, os.path.exists(os.path.join(self.dir, "no.css"))), (1, True, False), r.stderr)


@unittest.skipUnless(shutil.which("git"), "needs git")
class Pin(Tool):
    def setUp(self):
        super().setUp()
        self.write("kit/kit.json", json.dumps({"name": "toy", "version": "1.0.0", "repo": "someone/toy", "files": ["README.md", "python/a.py"]}))
        self.write("kit/README.md", "hello\n")
        self.write("kit/python/a.py", "x = 1\n")
        self.write("kit/tests/t.py", "not listed\n")
        self.git("init", "-q")
        self.commit()
        self.git("tag", "1.0.0")

    def git(self, *args):
        return subprocess.run(["git", "-C", os.path.join(self.dir, "kit"), "-c", "user.name=T", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def pin(self, *args):
        r = self.run_tool("pin.py", *args)
        return r.returncode, (r.stdout + r.stderr).strip()

    def test_copy_check_and_move_to_a_new_version(self):
        self.write("vendor/other/f.txt", "another kit's file")
        self.assertEqual(self.pin("copy", "kit", "vendor", "--txt"), (0, "pinned toy 1.0.0 (%s), 3 files" % self.git("rev-parse", "HEAD")[:7]))
        with open(os.path.join(self.dir, "vendor", "VERSIONS.json")) as f:
            entry = json.load(f)["toy"]
        self.assertEqual((entry["version"], entry["repo"], entry["commit"], sorted(entry["files"])), ("1.0.0", "someone/toy", self.git("rev-parse", "HEAD"), ["README.md", "python/a.py", "python/a.py.txt"]))
        shutil.rmtree(os.path.join(self.dir, "vendor", "other"))
        self.assertEqual(self.pin("check", "vendor"), (0, "vendor: ok"))
        self.write("kit/python/a.py", "x = 2\n")
        self.assertIn("aren't committed", self.pin("copy", "kit", "vendor")[1])
        self.commit()
        self.assertIn("pinned toy 1.0.0+", self.pin("copy", "kit", "vendor")[1])   # past the tag, and it says so
        self.assertFalse(os.path.exists(os.path.join(self.dir, "vendor", "toy", "python", "a.py.txt")))

    def test_check_names_every_kind_of_change(self):
        self.pin("copy", "kit", "vendor", "--txt")
        self.write("page.js", "start\nhello\nend\n")
        self.assertEqual(self.pin("check", "vendor", "--holds", "toy/README.md=page.js"), (0, "vendor: ok"))
        self.write("vendor/toy/python/a.py", "x = 3\n")
        self.write("vendor/toy/new.txt", "")
        self.write("vendor/stray.txt", "")
        os.remove(os.path.join(self.dir, "vendor", "toy", "README.md"))
        code, said = self.pin("check", "vendor", "--holds", "toy/python/a.py=page.js,none.js")
        self.assertEqual((code, sorted(said.splitlines())), (1, sorted(["vendor: 7 problems"] + ["PROBLEM vendor: " + x for x in (
            "changed since it was pinned: toy/python/a.py", "differs from its .txt copy: toy/python/a.py", "missing: toy/README.md", "not in VERSIONS.json: toy/new.txt", "not in VERSIONS.json: stray.txt",
            "page.js doesn't hold toy/python/a.py word for word", "can't check none.js against toy/python/a.py: No such file or directory")])))
        self.assertIn("changed by hand", self.pin("copy", "kit", "vendor")[1])   # a hand edit is not overwritten


if __name__ == "__main__":
    unittest.main()
