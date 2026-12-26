# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The kit itself: nothing embedded changes by accident, nothing personal or outside gets into what pages take, and the
version is the same everywhere."""
import hashlib, json, os, re, subprocess, tempfile, unittest
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(KIT, *parts), encoding="utf-8") as f:
        return f.read()


ABOUT = json.loads(read("kit.json"))
EMBEDDED = [f for f in ABOUT["files"] if f.startswith("web/") or f.endswith(".css")]   # what ends up inside a page


class Repo(unittest.TestCase):
    def test_embedded_files_change_only_on_purpose(self):
        golden = json.loads(read("tests", "golden.json"))
        self.assertEqual(sorted(golden), sorted(EMBEDDED))
        for rel, want in golden.items():
            with open(os.path.join(KIT, rel), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), want, rel + " changed. If that was on purpose, it is a new version: write the new sum in tests/golden.json")

    def test_pages_are_offered_every_piece(self):
        here = {d + "/" + f for d in ("web", "python", "fonts") for f in os.listdir(os.path.join(KIT, d)) if f != "__pycache__"}
        self.assertEqual(here - set(ABOUT["files"]), set())
        self.assertEqual([f for f in ABOUT["files"] if not os.path.isfile(os.path.join(KIT, f))], [])

    def test_one_version(self):
        newest = re.search(r"^## (\S+)", read("CHANGELOG.md"), re.M)[1]
        self.assertEqual(newest, ABOUT["version"])
        self.assertEqual(re.findall(r"--branch (\S+)", read("README.md")), [newest])

    def test_embedded_scripts_ask_for_nothing_outside(self):
        """an address in a comment is fine"""
        for rel in EMBEDDED:
            code = re.sub(r"/\*.*?\*/|(?m:(?<!:)//.*$)", "", read(*rel.split("/")), flags=re.S)
            code = re.sub(r"base64,[A-Za-z0-9+/=]+", "", code)
            self.assertEqual(re.findall(r"(?i)https?:|wss?:|(?<![\w/])//\w|@import|XMLHttpRequest|sendBeacon", code), [], rel)

    def test_embedded_scripts_run_in_old_browsers(self):
        """pages check their scripts as ES5"""
        for rel in EMBEDDED:
            if rel.endswith(".js"):
                code = re.sub(r"/\*.*?\*/|(?m://.*$)|\"[^\"\n]*\"|'[^'\n]*'", "''", read(*rel.split("/")), flags=re.S)
                self.assertEqual(re.findall(r"=>|`|\b(?:let|const|class|async|await)\b|\?\.|\.\.\.", code), [], rel)
                with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as f:
                    f.write("(function () {\n" + read(*rel.split("/")) + "\n})();")
                    f.flush()
                    r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr)

    def test_nothing_personal_in_what_a_page_takes(self):
        """no email address, no home folder and no link to somebody's own Claude page"""
        personal = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}|/(?:Users|home)/\w|claude\.ai/\w", re.I)
        for rel in ABOUT["files"] + ["example/" + f for f in ("build.py", "src/page.html", "src/page.css", "src/app/01-sun.js", "src/app/02-print.js")]:
            found = personal.findall(re.sub(r"base64,[A-Za-z0-9+/=]+", "", read(*rel.split("/"))))
            self.assertEqual(found, [], rel)


if __name__ == "__main__":
    unittest.main()
