# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""python/artplace.py on invented pictures. Needs Pillow."""
import base64, io, os, stat, subprocess, sys, tempfile, unittest, zipfile
from PIL import Image, ImageCms, ImageDraw
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KIT, "python"))
import artplace

PAGE = '<script>\nvar ICONS = {"old":"\\u003cpath d=\\"M0 0\\"/>"};\nvar ART = {kept: "data:image/webp;base64,QQ"};\nvar after = 1;\n</script>\n'
SHAPE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M0 0L5 5" fill="#000"/></svg>'
SETTINGS = dict(masks={"logo": 256}, backdrops={"sky": 800}, icon_svgs={"mark.svg": "mark"})


def file(im, kind="PNG", **how):
    b = io.BytesIO()
    im.save(b, kind, **how)
    return b.getvalue()


def ink():
    im = Image.new("RGBA", (600, 400), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((50, 50, 550, 350), fill=(0, 0, 0, 255))
    return im


def sky(size=(1600, 900), colour=(20, 40, 80)):
    return Image.new("RGB", size, colour)


class ArtPlace(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.warned = []

    def zip(self, *files, name="a.zip"):
        path = os.path.join(self.dir.name, name)
        with zipfile.ZipFile(path, "w") as z:
            for n, data in files:
                z.writestr(n, data)
        return path

    def place(self, *files, page=PAGE, **more):
        return artplace.place(page, [self.zip(*files)], warn=self.warned.append, **{**SETTINGS, **more})

    def picture(self, page, name):
        return Image.open(io.BytesIO(base64.b64decode(artplace.read_object(page, "ART")[0][name].split(",", 1)[1])))

    # ---------- the page ----------
    def test_places_and_keeps(self):
        page, placed, notes = self.place(("logo.png", file(ink())), ("sky.png", file(sky())), ("mark.svg", SHAPE), ("other.png", file(sky())), ("__MACOSX/._logo.png", b"junk"))
        self.assertEqual(sorted(placed), ["logo", "mark", "sky"])
        self.assertEqual((notes[0][:12], notes[1][:11]), ("logo 256x171", "sky 800x450"))
        self.assertEqual(list(artplace.read_object(page, "ART")[0]), ["kept", "logo", "sky"])
        self.assertIn(r'var ICONS = {"old":"\u003cpath d=\"M0 0\"/>","mark":"\u003cpath d=\"M0 0L5 5\" fill=\"#000\"/>"};' + "\nvar ART = {kept: \"data:image/webp;base64,QQ\", logo: ", page)
        self.assertTrue(page.endswith('"};\nvar after = 1;\n</script>\n'))
        self.assertEqual(self.warned, [])

    def test_every_way_of_writing_a_name_survives(self):
        old = "var ART={'single':'data:1',\"double\" : \"data:2\",bare:\"data:3\", \"with-hyphen\": \"data:4\",\n  empty: \"\",}; var next = {a: 1}; // kept\n"
        page, _, _ = self.place(("sky.png", file(sky())), page=old)
        art = artplace.read_object(page, "ART")[0]
        self.assertEqual({k: v for k, v in art.items() if k != "sky"}, {"single": "data:1", "double": "data:2", "bare": "data:3", "with-hyphen": "data:4", "empty": ""})
        self.assertTrue(page.endswith("}; var next = {a: 1}; // kept\n"))
        r = subprocess.run(["node", "-e", page + "console.log(ART['with-hyphen'], next.a)"], capture_output=True, text=True)
        self.assertEqual(r.stdout, "data:4 1\n", r.stderr)

    def test_stops_when_it_cannot_read_the_page(self):
        for bad in ("var ART = {a: b};", "var ART = {a: \"data:1\", ...more};", "var ART = {a: \"data:1\"", "var x = 1;", "var ART = {};\nvar ART = {};"):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.place(("sky.png", file(sky())), page=bad)

    def test_the_command(self):
        path, link = os.path.join(self.dir.name, "p.html"), os.path.join(self.dir.name, "link.html")
        with open(path, "wb") as f:
            f.write(PAGE.replace("\n", "\r\n").replace("after", "caf\u00e9").encode("utf-8"))
        os.chmod(path, 0o640)
        os.symlink(path, link)
        script = os.path.join(self.dir.name, "placeart.py")
        with open(script, "w") as f:
            f.write("import sys; sys.path.insert(0, %r)\nimport artplace\nartplace.main(page='nowhere.html', want={'logo', 'sky', 'end'}, **%r)\n" % (os.path.join(KIT, "python"), SETTINGS))

        def run(*args):
            r = subprocess.run([sys.executable, "-I", script, *args, "--page", link], capture_output=True, text=True)
            with open(path, "rb") as f:
                return r, f.read()
        before = run(self.zip(("nothing.txt", "x")))[1]
        r, page = run(self.zip(("Logo.PNG", file(ink())), ("sky.png", file(sky()))), "--skip", "sky")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("skipped sky.png", r.stdout)
        self.assertIn("still to come: end, sky | page is now", r.stdout)
        self.assertEqual((page.count(b"\r\n"), page.count(b"\n")), (before.count(b"\n"),) * 2)
        self.assertIn("caf\u00e9".encode("utf-8"), page)
        self.assertEqual((stat.S_IMODE(os.stat(path).st_mode), os.path.islink(link)), (0o640, True))
        r, after = run(self.zip(("logo.png", file(ink())), ("mark.svg", "<svg><script/></svg>")))
        self.assertEqual((r.returncode, after), (1, page))
        self.assertIn("the page is unchanged. mark.svg: <script> is not allowed", r.stderr)
        self.assertEqual(sorted(os.listdir(self.dir.name)), ["a.zip", "link.html", "p.html", "placeart.py"])

    def test_a_page_that_names_no_pictures(self):
        """scripts written for 0.2.0 set their names another way, and must not look as if they worked"""
        with self.assertRaisesRegex(ValueError, "given no pictures to look for"):
            artplace.place(PAGE, [self.zip(("sky.png", file(sky())))])

    def test_a_page_with_a_rule_of_its_own(self):
        def after(name, art, notes):
            art.pop("kept", None)
            notes.append("dropped kept")
        page, _, notes = self.place(("sky.png", file(sky())), after=after)
        self.assertEqual((list(artplace.read_object(page, "ART")[0]), notes[0]), (["sky"], "dropped kept"))

    # ---------- which file ----------
    def test_two_files_for_one_name(self):
        with self.assertRaisesRegex(ValueError, "two different files for sky: day/sky.png and night/sky.jpg"):
            self.place(("day/sky.png", file(sky())), ("night/sky.jpg", file(sky(), "JPEG")))
        self.assertEqual(self.place(("a/sky.png", file(sky())), ("b/sky.png", file(sky())))[1], ["sky"])   # the same file twice
        self.assertEqual(self.place(("SKY.png", file(sky())), backdrops={"Sky": 800})[1], ["Sky"])

    def test_a_file_that_is_not_a_picture(self):
        with self.assertRaisesRegex(ValueError, "sky.png can't be read as a picture"):
            self.place(("sky.png", b"hello"))

    # ---------- how it looks ----------
    def test_turned_photos_stand_up(self):
        im, note = sky((900, 600)), Image.Exif()
        im.paste((250, 0, 0), (0, 0, 900, 60))   # the top of the stored picture is the right side of the photo
        note[274] = 6
        got = self.picture(self.place(("sky.jpg", file(im, "JPEG", exif=note, quality=95)))[0], "sky")
        self.assertEqual(got.size, (600, 900))
        self.assertGreater(got.convert("RGB").getpixel((590, 450))[0], 200)
        self.assertLess(got.convert("RGB").getpixel((10, 450))[0], 60)
        self.assertFalse(got.info.get("exif"))

    def test_colours_come_through_a_profile(self):
        """a picture with a wide-gamut profile is turned into the colors browsers assume"""
        lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
        plain = self.picture(self.place(("sky.png", file(sky(colour=(200, 60, 60)), icc_profile=lab.tobytes())))[0], "sky").convert("RGB").getpixel((9, 9))
        self.assertTrue(all(abs(a - b) < 4 for a, b in zip(plain, (200, 60, 60))), plain)
        got = self.picture(self.place(("sky.png", file(sky(colour=(200, 60, 60)), icc_profile=swapped_profile())))[0], "sky").convert("RGB").getpixel((9, 9))
        self.assertGreater(got[1], got[0] + 80, got)   # the profile says the first number is green
        self.place(("sky.png", file(sky(), icc_profile=b"broken")))
        self.assertIn("a colour profile that can't be read", self.warned[-1])

    def test_see_through_and_small_backdrops(self):
        got = self.picture(self.place(("sky.png", file(ink())))[0], "sky")
        self.assertEqual((got.size, got.convert("RGBA").getpixel((0, 0))[3]), ((600, 400), 0))
        self.assertEqual([w.split(",")[0] for w in self.warned], ["sky.png is see-through in places", "sky.png is 600 px wide and the page wants 800"])

    def test_masks(self):
        small = file(ink().resize((60, 40)), "WEBP", lossless=True)
        page = self.place(("logo.webp", small))[0]
        self.assertEqual(base64.b64decode(artplace.read_object(page, "ART")[0]["logo"].split(",")[1]), small)   # as the designer saved it
        note = Image.Exif()
        note[271] = "a camera"
        page = self.place(("logo.webp", file(ink().resize((60, 40)), "WEBP", lossless=True, exif=note)))[0]
        self.assertFalse(self.picture(page, "logo").info.get("exif"))   # but never with a camera's notes
        self.assertEqual(self.warned, [])
        self.place(("logo.png", file(sky())))
        self.assertIn("no transparency", self.warned[0])


def swapped_profile():
    """sRGB with red and green trading places, made by swapping two tags of the plain profile"""
    raw = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    r, g = (raw.index(tag, 128) for tag in (b"rXYZ", b"gXYZ"))
    raw[r:r + 4], raw[g:g + 4] = b"gXYZ", b"rXYZ"
    return bytes(raw).replace("sRGB".encode("utf-16-be"), "swap".encode("utf-16-be"))


class Icons(unittest.TestCase):
    def inner(self, inside, root='viewBox="0 0 24 24"'):
        return artplace.svg_inner('<?xml version="1.0"?><!-- made by hand --><svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:ink="http://ink.example/" %s>%s</svg>' % (root, inside), "a.svg")

    def test_plain_shapes_come_through_as_they_are(self):
        self.assertEqual(self.inner('<path d="M0 0L5 5" fill="#000"/> <circle cx="1" cy="2" r="3"></circle>'), '<path d="M0 0L5 5" fill="#000"/><circle cx="1" cy="2" r="3"/>')

    def test_other_programs_ways_of_writing_it(self):
        got = self.inner("""<title>A mark</title><desc>x</desc><metadata><ink:x/></metadata><defs/><ink:view zoom="2"/>
            <g id="Layer_1" ink:label="one"><path class="a" d='M0 0
            L5 5' style="fill:none; stroke-width:2;-ink-font:x"/></g>
            <g transform="rotate(45 12 12)" fill="rgb(1, 2, 3)"><polyline points="1,2 3,4"/><polygon points="1,2 3,4 5,6"><title>t</title></polygon></g>""")
        self.assertEqual(got, '<path d="M0 0 L5 5" fill="none" stroke-width="2"/><g transform="rotate(45 12 12)" fill="rgb(1, 2, 3)"><polyline points="1,2 3,4"/><polygon points="1,2 3,4 5,6"/></g>')

    def test_paint_and_size_set_on_the_svg_itself(self):
        line = '<path d="M1 1"/>'
        self.assertEqual(self.inner(line, 'viewBox="0 0 24 24" width="48" fill="none" stroke="currentColor"'), '<g fill="none" stroke="currentColor"><path d="M1 1"/></g>')
        self.assertEqual(self.inner(line, 'viewBox="0 0 48 24"'), '<g transform="translate(0 6) scale(0.5)"><path d="M1 1"/></g>')
        self.assertEqual(self.inner(line, 'viewBox="-8 -8 16 16"'), '<g transform="translate(12 12) scale(1.5)"><path d="M1 1"/></g>')
        self.assertEqual(self.inner(line, 'width="96px" height="96"'), '<g transform="translate(0 0) scale(0.25)"><path d="M1 1"/></g>')
        self.assertEqual(self.inner(line, ""), line)

    def test_anything_else_stops(self):
        for bad in ("<script>alert(1)</script>", '<image href="x.png"/>', '<path d="M0 0" onclick="x()"/>', "<style>.a{fill:red}</style><path class='a' d='M0 0'/>", '<path d="M0 0" fill="url(#a)"/>',
                    '<path d="M0 0" style="fill:URL(#a)"/>', '<path d="M0 0" style="filter:none"/>', '<text x="1">hi</text>', '<use xlink:href="#a"/>', '<path xlink:href="#a" d="M0 0"/>', '<path d="M0 0"><animate/></path>',
                    '<g clip-path="url(#c)"><path d="M0 0"/></g>', '<defs><clipPath id="c"/></defs>', "", "<g/>", '<path d="M0 0&quot;>"/>'):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.inner(bad)
        for whole in ("not svg", "<html/>", "<svg><path d='M0 0'></svg>", '<!DOCTYPE svg [<!ENTITY a "M0 0">]><svg><path d="&a;"/></svg>', '<svg viewBox="0 0 0 0"><path d="M0 0"/></svg>'):
            with self.subTest(whole), self.assertRaises(ValueError):
                artplace.svg_inner(whole, "a.svg")


if __name__ == "__main__":
    unittest.main()
