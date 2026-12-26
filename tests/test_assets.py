# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""web/assets.js in a real browser. Needs Playwright and Chrome (see browser.py)."""
import json, os, sys, unittest
from browser import KIT, BrowserCase, SlowServer
sys.path.insert(0, os.path.join(KIT, "python"))
import pagekit

PIC = pagekit.read_pictures(os.path.join(KIT, "example", "assets"), ["compass-mark"])["compass-mark"]
HEAD = '<!DOCTYPE html><html><head><meta charset="utf-8">%s</head><body><p>words</p>'
LOADER = "<script>" + pagekit.read_kit("web", "assets.js") + "</script>"
DRAWN = "(name) => { var i = document.querySelector('img[data-a=\"' + name + '\"]'); return i.complete && i.naturalWidth > 0; }"


def img(name):
    return '<img data-a="%s">' % name


def tail(packs, **how):
    return pagekit.packs_html(packs, **how) + "</body></html>"


class Loader(BrowserCase):
    def open(self, body, packs, before="", **how):
        self.page.set_content(HEAD % (before + LOADER) + body + tail(packs, **how))

    def drawn(self, *names):
        for n in names:
            self.page.wait_for_function(DRAWN, arg=n)

    def js(self, code):
        return self.page.evaluate(code)

    def warned(self, part):
        return sum(part in s for s in self.said)

    # ---------- when a pack opens ----------
    def test_pictures_show_while_the_page_is_still_arriving(self):
        first, second = tail({"core": {"a": PIC}, "scene": {"b": PIC}}).split('<script type="application/json" id="pack-scene">')
        log = "<script>window.log = []; Assets.ready('scene', function (s) { log.push('scene ' + s); });</script>"
        site = SlowServer(self, HEAD % LOADER + log + img("a") + img("b"), first, '<script type="application/json" id="pack-scene">' + second[:200], second[200:].replace("</body></html>", ""), "<p id=last></p></body></html>")
        site.send()
        self.page.goto(site.url, wait_until="commit")
        self.page.wait_for_function("window.log && document.querySelectorAll('img').length === 2")
        self.assertEqual(self.js("Assets.status('a')"), "loading")
        site.send()
        self.drawn("a")
        self.assertEqual(self.js("[document.readyState, Assets.status('a'), Assets.status('b'), Assets.status('zz')]"), ["loading", "ready", "loading", "missing"])
        site.send()   # half of the second pack: it must wait for the rest
        self.page.wait_for_function("(document.getElementById('pack-scene') || {textContent: ''}).textContent.length > 100")
        self.assertEqual(self.js("[log, Assets.has('b')]"), [[], False])
        site.send()
        self.drawn("b")
        self.assertEqual(self.js("[document.readyState, document.getElementById('last'), log]"), ["loading", None, ["scene ok"]])
        site.send()
        self.page.wait_for_function("document.readyState === 'complete'")
        self.assertEqual(self.js("log"), ["scene ok"])
        self.assertEqual(self.said, [])

    def test_ready_waits_for_core_too(self):
        packs = tail({"scene": {"b": PIC}, "core": {"a": PIC}}, index=False)
        scene, core = packs.split('<script type="application/json" id="pack-core">')
        site = SlowServer(self, HEAD % LOADER + "<script>window.log = []; Assets.ready('scene', function () { log.push(Assets.has('a') && Assets.has('b')); });</script>" + scene, '<script type="application/json" id="pack-core">' + core)
        site.send()
        self.page.goto(site.url, wait_until="commit")
        self.page.wait_for_function("window.Assets && Assets.has('b')")
        self.assertEqual(self.js("log"), [])
        site.send()
        self.page.wait_for_function("log.length")
        self.assertEqual(self.js("log"), [True])

    def test_a_pack_nobody_asked_for_stays_closed(self):
        self.open(img("a"), {"core": {"a": PIC}, "scene": {"b": PIC}})
        self.drawn("a")
        self.assertEqual(self.js("[Assets.status('b'), Assets.has('b'), document.getElementById('pack-scene').textContent.length > 100]"), ["closed", False, True])
        self.js("new Promise(function (res) { Assets.ready('scene', res); })")
        self.assertEqual(self.js("[Assets.status('b'), Assets.url('b').slice(0, 5), document.getElementById('pack-scene').textContent]"), ["ready", "blob:", ""])

    def test_packs_written_without_an_index(self):
        """pages built before 0.3.0 wrote their packs that way. They open early too"""
        core, scene = ('<script type="application/json" id="pack-%s">%s</script>\n' % (p, json.dumps({n: PIC})) for p, n in (("core", "a"), ("scene", "b")))
        site = SlowServer(self, HEAD % LOADER + img("a") + img("zz") + core + "<!-- more -->", scene + "</body></html>")
        site.send()
        self.page.goto(site.url, wait_until="commit")
        self.page.wait_for_function("document.querySelector('img[data-a=a]')")
        self.drawn("a")
        self.assertEqual(self.js("[document.readyState, Assets.status('b'), Assets.status('zz')]"), ["loading"] * 3)
        site.send()
        self.page.wait_for_function("document.readyState === 'complete'")
        self.assertEqual(self.js("[Assets.status('a'), Assets.status('b'), Assets.status('zz')]"), ["ready", "closed", "closed"])   # zz might be in there
        self.js("new Promise(function (res) { Assets.ready('scene', res); })")
        self.assertEqual(self.js("[Assets.status('b'), Assets.status('zz')]"), ["ready", "missing"])
        self.assertEqual(self.warned('no pack has a picture called "zz"'), 1)

    # ---------- when something is wrong ----------
    def test_ready_always_runs_and_says_how_it_went(self):
        page = HEAD % LOADER + "<script>window.log = []; ['core', 'scene', 'gone'].forEach(function (p) { Assets.ready(p, function (s) { log.push(p + ' ' + s); }); });</script>"
        packs = tail({"core": {"a": PIC}, "scene": {"b": PIC}}).replace('id="pack-core">{', 'id="pack-core">{oops')
        self.page.set_content(page + packs)
        self.page.wait_for_function("log.length === 3")
        self.assertEqual(sorted(self.js("log")), ["core bad", "gone none", "scene ok"])
        self.assertEqual(self.js("Assets.state().packs"), {"core": "bad", "scene": "ok", "gone": "none"})
        self.assertEqual(self.warned('art pack "core" is damaged'), 1)

    def test_one_part_failing_does_not_stop_the_next(self):
        log = "<script>window.log = []; Assets.ready('core', function () { throw new Error('first part broke'); }); Assets.ready('core', function () { log.push('second'); });</script>"
        self.open(log + img("a"), {"core": {"a": PIC}})
        self.drawn("a")
        self.assertEqual(self.js("log"), ["second"])
        self.page.wait_for_function("1")
        self.assertEqual(self.errors, ["first part broke"])   # still reported, so nobody misses it
        self.errors.clear()

    def test_damaged_pictures_leave_the_others_alone(self):
        self.open(img("other") + img("text") + img("a"), {"core": {"other": "QUFB", "text": "not base64!", "drawing": "QUFB", "a": PIC}})
        self.drawn("a")
        self.assertIsNone(self.js("Assets.img('drawing')"))
        self.page.wait_for_function("Assets.state().missing.length === 3")
        self.assertEqual(self.js("[Assets.state().mode].concat(['other', 'text', 'drawing', 'a'].map(Assets.status))"), ["blob", "missing", "missing", "missing", "ready"])
        for name in ("other", "text", "drawing"):
            self.assertEqual(self.warned('the picture "%s" is damaged' % name), 1)

    def test_browsers_that_refuse_blob_pictures(self):
        refusals = {"a dead address": "URL.createObjectURL = function () { return 'blob:nothing-here'; };", "an error": "URL.createObjectURL = function () { throw new Error('no'); };"}
        for what, code in refusals.items():
            with self.subTest(what):
                self.page = self.tab()
                self.open(img("a") + "<script>Assets.ready('core', function () { window.canvasPicture = Assets.img('a'); });</script>", {"core": {"a": PIC}}, "<script>" + code + "</script>")
                self.drawn("a")
                self.assertEqual(self.js("canvasPicture.then(function (i) { return i && i.naturalWidth; })"), 96)
                self.assertEqual(self.js("[Assets.state().mode, Assets.url('a').slice(0, 23)]"), ["data", "data:image/webp;base64,"])
                self.assertEqual(self.js("document.querySelectorAll('style[data-art]').length"), 1)
                # a page whose pictures come only from its own script
                self.page = self.tab()
                self.page.set_content(HEAD % ("<script>" + code + "</script>" + LOADER) + img("s") + "<script>Assets.add({ s: '" + PIC + "' });</script></body></html>")
                self.drawn("s")

    # ---------- what a page asks for ----------
    def test_changing_the_name_changes_the_picture(self):
        self.open(img("a"), {"core": {"a": PIC, "b": PIC}})
        self.drawn("a")
        self.js("document.querySelector('img').setAttribute('data-a', 'b')")
        self.page.wait_for_function("document.querySelector('img').src === Assets.url('b')")
        self.js("document.body.insertAdjacentHTML('beforeend', '<div><img data-a=\"a\" id=\"late\"></div>')")
        self.page.wait_for_function("document.getElementById('late').src === Assets.url('a')")
        self.js("document.querySelector('img').setAttribute('data-a', 'nope')")
        self.page.wait_for_function("Assets.state().missing.length")
        self.assertFalse(self.js("document.querySelector('img').hasAttribute('src')"))   # not the last picture under a new name
        self.assertEqual(self.warned('no pack has a picture called "nope"'), 1)

    def test_pictures_for_css_a_canvas_and_a_copy(self):
        self.open('<div id="d" style="background:#222 var(--a-a, none)"></div>', {"core": {"a": PIC}})
        self.page.wait_for_function("getComputedStyle(document.getElementById('d')).backgroundImage.indexOf('blob:') >= 0")
        self.assertEqual(self.js("Assets.img('a').then(function (i) { return [i.naturalWidth, i.naturalHeight]; })"), [96, 96])
        want = "data:image/webp;base64," + PIC
        self.assertEqual(self.js("Promise.all([Assets.data('a'), Assets.data(Assets.url('a')), Assets.data('zz'), Assets.img('zz')])"), [want, want, None, None])


if __name__ == "__main__":
    unittest.main()
