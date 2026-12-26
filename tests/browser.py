# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A Chrome for the tests that need one.
It looks at CHROME (a path), then the usual places on a Mac and on Linux, then Playwright's own copy. Without Playwright
or a browser those tests are skipped, and say so. KIT_STRICT=1 makes that a failure: the automatic run uses it, so a run
that tested nothing can't look like a pass."""
import os, shutil, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRICT = os.environ.get("KIT_STRICT") == "1"
PLACES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "/opt/pw-browsers/chromium")


def skip(why):
    if STRICT:
        raise AssertionError(why + " (KIT_STRICT=1, so this counts as a failure)")
    raise unittest.SkipTest(why)


def chrome_path():
    return os.environ.get("CHROME") or next(filter(None, map(shutil.which, PLACES)), None)


class BrowserCase(unittest.TestCase):
    """self.page is a fresh tab; self.said collects its console; an error the page didn't catch fails the test unless
    the test takes it out of self.errors"""
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright, Error
        except ImportError:
            skip("Playwright isn't installed: pip install -r tests/requirements.txt")
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        try:
            cls.browser = cls.pw.chromium.launch(executable_path=chrome_path())
        except Error as e:
            skip("no Chrome to test with: set CHROME to its path. " + str(e).splitlines()[0])
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.tab()

    def tab(self, **options):
        page = self.browser.new_page(**options)
        self.addCleanup(page.close)
        self.said, self.errors = [], []
        page.on("console", lambda m: self.said.append(m.text))
        page.on("pageerror", lambda e: self.errors.append(e.message))
        return page

    def tearDown(self):
        self.assertEqual(self.errors, [])


class SlowServer:
    """serves one page in pieces. Each piece goes out only when the test calls send(), so a test can look at the page
    while the rest of it is still on its way"""
    def __init__(self, test, *pieces):
        gates = [threading.Event() for _ in pieces]

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/":   # the browser asks for an icon by itself
                    self.send_response(204)
                    return self.end_headers()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                for piece, gate in zip(pieces, gates):
                    gate.wait(30)
                    self.wfile.write(piece.encode("utf-8"))
                    self.wfile.flush()

            def log_message(self, *a):
                pass
        self.gates, self.sent = gates, 0
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d/" % server.server_port

        def close():
            for g in gates:
                g.set()
            server.shutdown()
            server.server_close()
        test.addCleanup(close)

    def send(self):
        self.gates[self.sent].set()
        self.sent += 1
