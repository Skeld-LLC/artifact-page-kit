# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The example page, built with example/build.py and used as a person would, on a screen and as a printed copy. Needs
Playwright and Chrome (see browser.py)."""
import os, subprocess, sys, tempfile, unittest
from browser import KIT, BrowserCase, SlowServer

STAND_IN = """window.claude = { use: function (name) { return Promise.resolve(name !== "downloads" ? null : { save: function (r) {
  return r.data.text().then(function (t) { window.saved = { name: r.filename, html: t }; return { status: "saved" }; }); } }); } };"""


class Example(BrowserCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        out = os.path.join(d.name, "index.html")
        r = subprocess.run([sys.executable, "-I", os.path.join(KIT, "example", "build.py"), out], capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr)
        with open(out, encoding="utf-8") as f:
            cls.html = f.read()

    def visit(self, html, before="", **options):
        """opens html and notes every address it asks for"""
        page = self.tab(**options)
        self.asked = []
        page.on("request", lambda r: self.asked.append(r.url))
        if before:
            page.add_init_script(before)
        self.site = SlowServer(self, html)
        self.site.send()
        page.goto(self.site.url)
        return page

    def outside(self):
        """a favicon is the browser's own idea"""
        return [u for u in self.asked if not u.startswith(("data:", "blob:")) and u not in (self.site.url, self.site.url + "favicon.ico")]

    def ready(self, page):
        page.wait_for_selector("html[data-scene=ok]")
        page.wait_for_function("document.querySelector('h1 img').naturalWidth > 0")
        page.evaluate("document.fonts.ready")

    def test_the_page(self):
        for width, zone in ((360, "America/Los_Angeles"), (1100, "Asia/Tokyo"), (1100, "UTC")):
            with self.subTest(width=width, zone=zone):
                page = self.visit(self.html, STAND_IN, viewport={"width": width, "height": 800}, timezone_id=zone)
                self.ready(page)
                self.assertEqual(self.outside(), [])
                self.assertEqual(page.evaluate("[document.documentElement.scrollWidth, document.fonts.check('18px Jost'), document.fonts.check('600 40px \"Playfair Display\"'), Assets.state().missing.length]"), [width, True, True, 0])
                self.assertRegex(page.text_content("#sun-words"), r"^Where you are, the sun rises at [4-8]:\d\d AM and sets at [4-9]:\d\d PM\.$")
                self.assertEqual(self.said, [])

    def test_no_save_button_where_files_cannot_be_saved(self):
        page = self.visit(self.html)
        self.ready(page)
        self.assertFalse(page.locator("#print").is_visible())

    def test_the_printed_copy(self):
        page = self.visit(self.html, STAND_IN, viewport={"width": 1100, "height": 800})
        self.ready(page)
        page.get_by_label("Put out the stove").check()
        page.get_by_label("A note for the next guest").fill("Left the lamp full.")
        page.select_option("#leaving", label="Over the pass")
        page.click("#print")
        page.wait_for_selector("text=Saved. Open the file to print it.")
        saved = page.evaluate("saved")
        self.assertEqual(saved["name"], "hut-book.html")
        copy = self.visit(saved["html"], "window.print = function () { window.printed = true; };")
        copy.wait_for_function("window.printed")
        self.assertEqual(self.outside(), [])
        self.assertEqual(copy.evaluate("""[document.querySelector('h1 img').naturalWidth, document.getElementById('arc').naturalWidth, document.querySelectorAll('input')[1].checked, note.value, leaving.value,
            document.querySelector('details').open, document.fonts.check('18px Jost'), document.querySelectorAll('[data-print-mask]').length]"""), [96, 1200, True, "Left the lamp full.", "Over the pass", True, True, 1])
        copy.emulate_media(media="print")
        copy.set_viewport_size({"width": 700, "height": 900})   # about a sheet of paper
        self.assertLessEqual(copy.evaluate("document.documentElement.scrollWidth"), 700)
        self.assertFalse(copy.locator("text=Print this page").is_visible())


if __name__ == "__main__":
    unittest.main()
