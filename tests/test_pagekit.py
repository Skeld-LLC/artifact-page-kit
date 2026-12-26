# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""python/pagekit.py, the build helpers.
Run every test: python3 -m unittest discover -s tests (from the kit's folder; README, Tests, says what they need)."""
import base64, json, os, re, sys, tempfile, unittest
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KIT, "python"))
import pagekit


class Folder(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def write(self, name, data=b"x"):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path


class Join(Folder):
    def test_name_order_and_only_scripts(self):
        self.write("02-b.js", "var b = 2;\n")
        self.write("01-a.js", "var a = 1;\n")
        self.write("notes.txt", "ignored")
        self.write("._01-a.js", b"\x00\x05\x16\x07\xff")   # what a Mac leaves beside a file on some disks
        self.assertEqual(pagekit.join_feature_files(self.dir), '\n(function () {\n"use strict";\nvar a = 1;\nvar b = 2;\n})();\n')

    def test_a_file_without_a_last_line_break(self):
        self.write("01-a.js", "var a = 1; // done")
        self.write("02-b.js", "var b = 2; // done")
        self.assertEqual(pagekit.join_feature_files(self.dir), '\n(function () {\n"use strict";\nvar a = 1; // done\nvar b = 2; // done\n})();\n')


class AssetLinks(unittest.TestCase):
    def test_css(self):
        for link in ("assets/tx.webp", "'assets/tx.webp'", '"assets/tx.webp"', " assets/tx.webp ", "./assets/tx.webp"):
            with self.subTest(link):
                self.assertEqual(pagekit.rewrite_asset_refs("x{background:url(%s)}" % link, "")[::2], ("x{background:var(--a-tx,none)}", 1))
        self.assertEqual(pagekit.rewrite_asset_refs("x{background:url(assets/a-b_2.webp)}", "")[0], "x{background:var(--a-a-b_2,none)}")

    def test_markup(self):
        for link in ('src="assets/i_home.webp"', "src='assets/i_home.webp'", "src=assets/i_home.webp", 'src = "./assets/i_home.webp"', 'SRC="assets/i_home.webp"'):
            with self.subTest(link):
                self.assertEqual(pagekit.rewrite_asset_refs("", '<img alt="x" %s>' % link)[1:], ('<img alt="x" data-a="i_home">', 0, 1))
        for q in ("", "'", "&quot;", "&#39;"):
            with self.subTest(q):
                self.assertEqual(pagekit.rewrite_asset_refs("", '<i style="background:url(%sassets/tx.webp%s)"></i>' % (q, q))[1], '<i style="background:var(--a-tx,none)"></i>')

    def test_links_that_cannot_be_carried_stop_the_build(self):
        for css, shell in (("x{background:url(assets/tx.png)}", ""), ("x{background:url(assets/sub/tx.webp)}", ""), ("x{background:url(../assets/tx.webp)}", ""), ("", '<img srcset="assets/a.webp 2x">'),
                           ("", '<img src="/assets/a.webp">'), ("", '<img data-src="assets/a.webp">'), ("", '<video src="assets/a.webp"></video>'), ("", '<link rel="icon" href="assets/icon.svg">'),
                           ('x{background:url("assets/my photo.webp")}', ""), ("x{background:url(assets/a(1).webp)}", ""), ("", '<img src="assets/my photo.webp">'), ("", "<img src='assets/a(1).webp'>")):
            with self.subTest(css + shell):
                with self.assertRaisesRegex(ValueError, "assets/"):
                    pagekit.rewrite_asset_refs(css, shell)
                self.assertEqual(pagekit.rewrite_asset_refs(css, shell, strict=False), (css, shell, 0, 0))

    def test_links_a_script_makes(self):
        page = """<script>im.src = 'assets/' + name + '.webp'; b.src = `assets/${n}.webp`; c.src = "assets/a.webp?v=2"</script><img srcset="assets/b.webp 2x">"""
        self.assertEqual(pagekit.leftover_asset_refs(page), ["assets/", "assets/${n}.webp", "assets/a.webp", "assets/b.webp"])

    def test_what_is_not_a_link(self):
        css, shell = "/* was url(x/assets/a.png) and assets/b.png */ x{}", '<!-- assets/c.png --><a href="https://a.example/assets/d.png">my-assets/e.png</a><input accept="image/*">'
        self.assertEqual(pagekit.rewrite_asset_refs(css, shell), (css, shell, 0, 0))
        self.assertEqual(pagekit.leftover_asset_refs('<input accept="image/*"><img src="assets/z.png"><i title="*/">'), ["assets/z.png"])


class Packs(Folder):
    def test_what_the_loader_reads(self):
        out = pagekit.packs_html({"core": {"a": "QUFB", "b-2": "QkJC"}, "scene": {"c": "Q0ND"}})
        found = re.findall(r'<script type="application/json" id="pack-([\w-]+)">(.*?)</script>\n', out)
        self.assertEqual({k: json.loads(v) for k, v in found}, {"index": {"core": ["a", "b-2"], "scene": ["c"]}, "core": {"a": "QUFB", "b-2": "QkJC"}, "scene": {"c": "Q0ND"}})
        self.assertEqual([k for k, _ in found], ["index", "core", "scene"])
        self.assertNotIn("pack-index", pagekit.packs_html({"core": {}}, index=False))
        self.assertNotIn("</script><b>", pagekit.packs_html({"core": {"a": "</script><b>"}}))

    def test_names_that_would_break_the_page(self):
        for packs in ({"index": {}}, {'a"b': {}}, {"core": {"a b": ""}}, {"core": {"a.b": ""}}, {"core": {"a": ""}, "two": {"a": ""}}):
            with self.subTest(packs), self.assertRaises(ValueError):
                pagekit.packs_html(packs)

    def test_read_pictures(self):
        def webp(n):
            return b"RIFF\x04\x00\x00\x00WEBP" + n
        self.write("b.WEBP", webp(b"B"))
        self.write("a.webp", webp(b"A"))
        self.write(".DS_Store")
        self.write("notes.md")
        self.assertEqual({k: base64.b64decode(v)[12:] for k, v in pagekit.read_pictures(self.dir).items()}, {"a": b"A", "b": b"B"})
        self.assertEqual(list(pagekit.read_pictures(self.dir, ["b"])), ["b"])
        with self.assertRaisesRegex(ValueError, "no .webp in .* for: zz"):
            pagekit.read_pictures(self.dir, ["a", "zz"])
        for name in ("c.PNG", "c.jfif", "c.jxl", "c.webp"):   # the last is a text file with the wrong name
            path = self.write(name)
            with self.subTest(name), self.assertRaisesRegex(ValueError, name):
                pagekit.read_pictures(self.dir)
            os.remove(path)

    def test_missing_pictures(self):
        page = """<img data-a="a"><img data-a='gone'> x{background:var(--a-lost, none),var( --a-b )} /* var(--a-old) */
            '<img data-a="' + name + '">' "var(--a-" + name + ")" 'var(--a-plant_' + n + ')' <i xdata-a="no">"""
        self.assertEqual(pagekit.missing_pictures(page, {"core": {"a": ""}, "two": {"b": ""}}), ["gone", "lost"])

    def test_write_page(self):
        path = self.write("p.html", b"old")
        self.assertEqual(pagekit.write_page(path, "caf\u00e9\n"), 6)
        with self.assertRaisesRegex(ValueError, "the limit here is"):
            pagekit.write_page(path, "\u00e9" * 6, limit=11)
        with self.assertRaisesRegex(ValueError, "still points to files it doesn't carry: assets/x.webp"):
            pagekit.write_page(path, "<script>i.src = 'assets/x.webp'</script>")
        with open(path, "rb") as f:
            self.assertEqual(f.read(), b"caf\xc3\xa9\n")


class Blocks(unittest.TestCase):
    def test_drop_tail(self):
        t = "keep\n/* ---------- tail ----------\nAssets.add({ x: 1 });\n"
        self.assertEqual(pagekit.drop_tail(t, "\n/* ---------- tail ----------", "Assets.add", ");"), "keep\n")
        with self.assertRaises(ValueError):
            pagekit.drop_tail(t, "\n/* missing */")
        with self.assertRaises(ValueError):
            pagekit.drop_tail("Assets.add\n" + t, "\n/* ---------- tail ----------", "Assets.add")

    def test_splice(self):
        self.assertEqual(pagekit.splice("a\n/*@x*/\nb", "/*@x*/", "X\n"), "a\nX\nb")
        self.assertEqual(pagekit.splice("a\n/*@x*/\nb", "/*@x*/", "X // end"), "a\nX // end\nb")
        self.assertEqual(pagekit.splice("a\n/*@x*/\nb", "/*@x*/", ""), "a\nb")
        with self.assertRaises(ValueError):
            pagekit.splice("a\nb", "/*@x*/", "X")

    def test_holds_block(self):
        sun = pagekit.read_kit("web", "sun.js")
        self.assertTrue(pagekit.holds_block("var Env = (function () {\n" + sun + "})();", "web", "sun.js"))
        self.assertFalse(pagekit.holds_block(sun.replace("34.05", "34"), "web", "sun.js"))


if __name__ == "__main__":
    unittest.main()
