# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""web/printcopy.js: the page is copied in a real browser, and the copy is opened again as its own file. Needs
Playwright and Chrome (see browser.py)."""
import os, re, sys, unittest, zlib
from browser import KIT, BrowserCase, SlowServer
sys.path.insert(0, os.path.join(KIT, "python"))
import pagekit

PIC = pagekit.read_pictures(os.path.join(KIT, "example", "assets"), ["compass-mark"])["compass-mark"]
PAGE = """<!DOCTYPE html><html data-theme="dark"><head><title>Edition</title><meta charset="iso-8859-1"><meta http-equiv="refresh" content="900">
<style>body { background: #111; color: #eee; } .seal { width: 90px; height: 90px; background: #eee; -webkit-mask: var(--a-seal, none); mask: var(--a-seal, none); }
canvas { width: 50%%; height: 60px; }</style>%s</head>
<body class="opened other" onload="window.ranOnload = true"><div class="bar">bar</div><h1 onclick="nope()">Edition $&amp; $' caf\u00e9</h1>
<img data-a="mark" id="mark"><div class="seal" id="seal"></div>
<details><summary>Sources</summary><p>one</p></details><div class="more" style="height:0" aria-hidden="true">folded</div>
<form style="padding:0 10px"><input id="t" value="old"><input id="pw" type="password" value="s3cret"><input id="c1" type="checkbox"><input id="c2" type="checkbox" checked>
<input type="radio" name="r" id="r1" checked><input type="radio" name="r" id="r2"><select id="s"><option>one</option><option>two</option></select>
<textarea id="n">old</textarea><canvas id="cv" width="40" height="20">a square</canvas></form>
<a id="bad" href="javascript:alert(1)">bad</a><a id="good" href="https://example.com/#x">good</a><iframe srcdoc="x"></iframe>
<script>var y = 1;</script>%s</body></html>"""
USE = """() => { t.value = 'typed "this" <b>'; pw.value = 'hunter2'; c1.checked = true; c2.checked = false; r2.checked = true; s.selectedIndex = 1;
  n.value = '\\nfirst line blank </textarea><i>'; var c = cv.getContext('2d'); c.fillStyle = '#c00'; c.fillRect(0, 0, 20, 20); }"""


class PrintCopyTest(BrowserCase):
    def setUp(self):
        super().setUp()
        self.page.goto("about:blank")
        self.page.set_content(PAGE % ("<script>" + pagekit.read_kit("web", "assets.js") + "</script>",
                                      pagekit.packs_html({"core": {"mark": PIC, "seal": PIC, "unused": PIC}})))
        self.page.wait_for_function("Assets.has('seal') && document.getElementById('mark').naturalWidth")
        self.page.add_script_tag(path=os.path.join(KIT, "web", "printcopy.js"))
        self.page.evaluate(USE)

    def copy(self, options="{}"):
        return self.page.evaluate("PrintCopy.copyHtml(%s)" % options)

    def reopen(self, html, **options):
        """the copy as its own page, with no loader and no kit, counting how often it prints"""
        page = self.tab(**options)
        page.add_init_script("window.prints = 0; window.print = function () { window.prints++; };")
        site = SlowServer(self, html)
        site.send()
        page.goto(site.url)
        return page

    def test_carries_the_pictures(self):
        html = self.copy()
        self.assertNotIn("blob:", html)
        self.assertNotIn("--a-unused", html)
        page = self.reopen(html)
        self.assertEqual(page.evaluate("[mark.naturalWidth, getComputedStyle(seal).maskImage.slice(0, 27)]"), [96, 'url("data:image/webp;base64'])

    def test_a_picture_it_cannot_read(self):
        self.page.evaluate("mark.removeAttribute('data-a'); mark.src = 'blob:null/gone'")
        self.assertIn("Edition", self.copy())
        self.assertEqual([s for s in self.said if s.startswith("PrintCopy")], ["PrintCopy: 1 picture(s) could not be read, so the copy is without them"])

    def test_carries_what_was_typed_and_ticked(self):
        page = self.reopen(self.copy())
        self.assertEqual(page.evaluate("[t.value, pw.value, c1.checked, c2.checked, r1.checked, r2.checked, s.value, n.value]"),
                         ['typed "this" <b>', "", True, False, False, True, "two", "\nfirst line blank </textarea><i>"])
        self.assertEqual(page.evaluate("document.querySelector('h1').textContent"), "Edition $& $' caf\u00e9")
        self.assertNotIn("hunter2", self.copy())
        self.assertNotIn("s3cret", self.copy())

    def test_carries_drawings_at_their_size(self):
        live = self.page.evaluate("[cv.offsetWidth, cv.offsetHeight]")
        page = self.reopen(self.copy())
        got = page.evaluate("(async () => { var i = document.getElementById('cv'); await i.decode(); return [i.tagName, i.alt, i.offsetWidth, i.offsetHeight]; })()")
        self.assertEqual(got[:2], ["IMG", "a square"])
        for a, b in zip(got[2:], live):
            self.assertAlmostEqual(a, b, delta=1)

    def test_nothing_of_the_page_runs_in_the_copy(self):
        html = self.copy()
        for gone in ("var y", "PrintCopy", "pack-core", "javascript:", "iframe", "refresh", "iso-8859-1", "onclick", "onload"):
            self.assertNotIn(gone, html.replace("addEventListener('load'", ""))
        page = self.reopen(html)
        self.assertEqual(page.evaluate("[document.querySelectorAll('script').length, window.ranOnload === undefined, good.getAttribute('href'), document.characterSet]"),
                         [1, True, "https://example.com/#x", "UTF-8"])

    def test_the_page_shapes_its_copy(self):
        page = self.reopen(self.copy("""{ strip: ".bar,#good", unfold: ".more", rootAttrs: { "data-ed": "day" }, rootClass: "printcopy  two", bodyRemove: "opened", css: "h1 { letter-spacing: 3px }" }"""))
        self.assertEqual(page.evaluate("""[document.querySelector('.bar'), document.getElementById('good'), document.querySelector('.more').offsetHeight > 0, document.querySelector('details').open,
            document.documentElement.dataset.ed, document.documentElement.className, document.body.className, getComputedStyle(document.querySelector('h1')).letterSpacing]"""),
                         [None, None, True, True, "day", "printcopy two", "other", "3px"])
        self.assertEqual(self.page.evaluate("[document.querySelectorAll('.bar').length, document.body.className, document.querySelector('details').open]"), [1, "opened other", False])   # the page itself is untouched

    def test_dark_pages_print_dark_on_white(self):
        page = self.reopen(self.copy())
        look = "[getComputedStyle(document.body).color, getComputedStyle(document.body).backgroundColor, getComputedStyle(seal).backgroundColor]"
        self.assertEqual(page.evaluate(look), ["rgb(238, 238, 238)", "rgb(17, 17, 17)", "rgb(238, 238, 238)"])
        page.emulate_media(media="print")
        self.assertEqual(page.evaluate(look), ["rgb(17, 17, 17)", "rgba(0, 0, 0, 0)", "rgb(17, 17, 17)"])
        self.assertFalse(page.locator(".print-copy-bar").is_visible())
        page = self.reopen(self.copy("{ ink: false }"))   # the page's own colors, for a page with print styles
        page.emulate_media(media="print")
        self.assertEqual(page.evaluate(look)[0], "rgb(238, 238, 238)")

    def test_what_paper_keeps_besides_words(self):
        self.page.evaluate("""document.body.insertAdjacentHTML('beforeend', `<style>#paper * { print-color-adjust: exact; } #track { height: 8px; background: #333; position: relative; }
            #fill { position: absolute; inset: 0 20% 0 0; background: #0a0; } #dot::before { content: ""; display: inline-block; width: 9px; height: 9px; background: #c00; }
            #card { position: relative; background: #222; min-height: 200px; } #card::after, #behind { content: ""; position: absolute; inset: 0; background: #000; } #hero { height: 120px; background: linear-gradient(red, blue); }</style>
            <div id="paper"><div id="track"><i id="fill"></i></div><p id="dot">Late</p><div id="card"><i id="behind"></i>words</div><div id="hero"></div>
            <progress id="pr" value="0.4">40%</progress><svg width="90" height="20"><text id="st" y="15" fill="#eee">pale</text></svg><textarea id="e"></textarea><textarea id="w">ok</textarea></div>`)""")
        page = self.reopen(self.copy())
        plain = page.evaluate("getComputedStyle(pr).appearance")
        page.emulate_media(media="print")
        ground = lambda what, part="": page.evaluate("([w, p]) => { var c = getComputedStyle(document.getElementById(w), p || null); return c.backgroundImage === 'none' ? c.backgroundColor : 'picture'; }", [what, part])
        clear = "rgba(0, 0, 0, 0)"
        self.assertEqual({w: ground(w) for w in ("track", "fill", "hero")}, {"track": "rgb(51, 51, 51)", "fill": "rgb(0, 170, 0)", "hero": "picture"})
        self.assertEqual(ground("dot", "::before"), "rgb(204, 0, 0)")
        self.assertEqual([ground("dot"), ground("card"), ground("card", "::after"), ground("behind")], [clear] * 4)   # what lies behind words goes
        self.assertEqual(page.evaluate("[getComputedStyle(pr).appearance, getComputedStyle(st).fill, getComputedStyle(st).paintOrder]"), [plain, "rgb(17, 17, 17)", "stroke"])
        for box in ("e", "w"):
            self.assertGreater(page.evaluate("(b) => document.getElementById(b).offsetWidth", box), 150)

    def test_fades_switches_and_words_over_pictures(self):
        self.page.evaluate("""() => { document.body.insertAdjacentHTML('beforeend', `<style>#fade { mask-image: linear-gradient(#000 60%, transparent); } #edge { mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0); padding: 1px; height: 40px; }
            .sw { appearance: none; width: 40px; height: 20px; background: #ccc; } .sw:checked { background: #080; } #pic, #cell { position: relative; width: 96px; } #pic b { position: absolute; left: 20px; top: 40px; color: #fff; }
            #pill { position: relative; } #pill::before { content: ""; position: absolute; inset: 0; background: #000; } #low { position: absolute; inset: 0; background: #000; }</style>
            <ul id="fade"><li>one</li><li>two</li></ul><div id="edge"></div><input type="checkbox" class="sw" id="on" checked><div id="pic"><img data-a="mark"><b id="over">Over</b></div><p id="beside">Beside</p>
            <p id="pill">Pill</p><div id="cell"><i id="low"></i><span id="label" style="position:relative">Low</span></div>`); return new Promise(function (r) { setTimeout(r, 0); }); }""")
        page = self.reopen(self.copy())
        page.emulate_media(media="print")
        style = lambda what, key, part="": page.evaluate("([w, k, p]) => getComputedStyle(document.getElementById(w), p || null)[k]", [what, key, part])
        clear = "rgba(0, 0, 0, 0)"
        self.assertEqual([style("fade", "backgroundColor"), style("edge", "backgroundColor")], [clear, clear])   # a black block hid the words
        self.assertEqual([style("on", "appearance"), style("on", "backgroundColor")], ["auto", clear])
        self.assertEqual({w: (style(w, "webkitTextStrokeWidth"), style(w, "paintOrder")) == ("3px", "stroke") for w in ("over", "label", "beside")}, {"over": True, "label": True, "beside": False})
        self.assertEqual([style("over", "color"), style("pill", "backgroundColor", "::before")], ["rgb(17, 17, 17)", clear])
        page.evaluate("document.body.innerHTML = pic.outerHTML")
        # on paper Chrome grays a pale outline unless it is told not to, which no computed style shows
        drawn = b"".join(zlib.decompressobj().decompress(s) for s in re.findall(rb"FlateDecode[^>]*>>\s*stream\r?\n(.*?)endstream", page.pdf(), re.S))
        self.assertTrue(b"1 1 1 RG" in drawn, "the edge is not white on paper")

    def test_sheens_typed_words_and_late_arrivals(self):
        self.page.evaluate("""() => { document.body.insertAdjacentHTML('beforeend', `<style>.own { position: relative; width: 200px; height: 40px; } .own::after { content: ""; position: absolute; }
            #sheen::after { inset: 0 0 60% 0; background: linear-gradient(rgba(255,255,255,.04), rgba(255,255,255,.03)); } #arrow::after { right: 0; width: 14px; height: 14px; border: 2px solid transparent; border-top-color: #c60; }
            #spot::after { left: 0; width: 10px; height: 10px; background: rgba(200,30,30,.8); } #pic { position: relative; width: 96px; } #pic > * { position: absolute; left: 0; top: 20px; } #typed { background: #000; color: #fff; width: 80px; }
            #written::before { content: attr(data-l); color: #fff; } #torn { position: relative; height: 120px; } #torn i { position: absolute; inset: 0; background: #321; mask: var(--a-seal); }
            @keyframes late { from { opacity: 0; } to { opacity: 1; } } #late { animation: late 1s 60s both; }</style>
            <p class="own" id="sheen">Name</p><p class="own" id="arrow">Menu</p><p class="own" id="spot">Row</p><div id="pic"><img data-a="mark" style="position:static"><input id="typed" value="typed"><b id="written" data-l="Tonight"></b></div>
            <div id="torn"><i id="paper"></i><span style="position:relative">Torn</span></div><p id="late">Late</p>`); return new Promise(function (r) { setTimeout(r, 0); }); }""")
        for options in ("{}", "{ ink: false }"):
            page = self.reopen(self.copy(options))
            self.assertEqual(page.evaluate("getComputedStyle(late).opacity"), "0")
            page.emulate_media(media="print")
            self.assertEqual(page.evaluate("getComputedStyle(late).opacity"), "1", options)
        page = self.reopen(self.copy())
        page.emulate_media(media="print")
        style = lambda what, key, part="": page.evaluate("([w, k, p]) => getComputedStyle(document.getElementById(w), p || null)[k]", [what, key, part])
        self.assertEqual(style("sheen", "backgroundImage", "::after"), "none")   # the browser paints white in a sheen's place
        self.assertEqual([style("arrow", "borderTopColor", "::after"), style("arrow", "borderLeftColor", "::after")], ["rgb(204, 102, 0)", "rgba(0, 0, 0, 0)"])
        self.assertEqual(style("spot", "backgroundColor", "::after"), "rgba(200, 30, 30, 0.8)")
        self.assertEqual([style("typed", "backgroundColor"), style("typed", "printColorAdjust")], ["rgb(255, 255, 255)", "exact"])
        self.assertEqual(style("written", "webkitTextStrokeWidth", "::before"), "3px")
        self.assertEqual(style("paper", "backgroundColor"), "rgba(0, 0, 0, 0)")

    def test_prints_by_itself_once_and_by_its_button_any_time(self):
        page = self.reopen(self.copy("{ autoPrint: 1 }"))
        page.wait_for_function("prints === 1")
        page.reload()
        page.click("text=Print this page")
        page.wait_for_function("prints === 1")   # the button's, not the page's own
        page.evaluate("new Promise(function (r) { setTimeout(r, 50); })")
        self.assertEqual(page.evaluate("prints"), 1)
        page = self.reopen(self.copy("{ autoPrint: 0, button: false }"))
        page.evaluate("new Promise(function (r) { setTimeout(r, 50); })")
        self.assertEqual(page.evaluate("[prints, document.querySelectorAll('.print-copy-bar').length]"), [0, 0])

    def test_save(self):
        self.page.evaluate("window.dl = { save: function (r) { return r.data.text().then(function (t) { return [r.filename, r.data.type, t.length > 1000]; }); } }")
        for given, want in (("Edition-2026-12-13", "Edition-2026-12-13.html"), ("a.htm", "a.html"), ("b.HTML", "b.html")):
            self.assertEqual(self.page.evaluate("(n) => PrintCopy.save(dl, { filename: n })", given), [want, "text/html", True])
        self.assertEqual(self.page.evaluate("PrintCopy.save(Promise.resolve(dl))")[0], "page.html")
        self.assertEqual(self.page.evaluate("PrintCopy.save(null).catch(function (e) { return e.code; })"), "no_downloads")
        self.assertEqual(self.page.evaluate("PrintCopy.save({ save: function () { return Promise.reject({ code: 'dismissed' }); } }).catch(function (e) { return e.code; })"), "dismissed")


if __name__ == "__main__":
    unittest.main()
