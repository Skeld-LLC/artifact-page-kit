# Changelog

0.3.1 is the first public version. The versions before it were used only inside our own apps and can't be downloaded. Their
entries stay because the reasons behind the code are in them.

A tag never moves. A page moves to a new version on purpose (README, Moving to a new version).

## 0.3.1 (Dec 26, 2026)
- The first public version, under the Mozilla Public License 2.0.
- The code is the same as in 0.3.0, apart from license notices, comments and one message. Of the files a page embeds, only
  `web/printcopy.js` differs, in two comments. Its sum in `tests/golden.json` changed with it.
- `pagekit.write_page` says "the limit here is 16.0 MB" when a page is too large. It used to say that Claude publishes no more
  than that, and the limit is 23 MiB now (`docs/FIELD_NOTES.md`). Its test expects the new words.
- `LICENSE` and `docs/DESIGN.md` are among the files a page takes with `pin.py copy`. The font license moved to `docs/licenses/OFL-1.1.txt`.
- The notes at the top of `fontfaces.py` name Fontsource 5.3.1, the version the kit's fonts come from. The tool stops on
  6.0.0, as it did before.
- The example page says in a comment that it holds scripts under the Mozilla Public License.
- `docs/FIELD_NOTES.md` is shorter. It has what we saw on published pages, what Anthropic's public pages say, and our own
  advice.
- README: what a Claude artifact is, a page built from start to finish, what the kit doesn't do, and the license.
- `NOTICE` says where the fonts, the time zone files and the sun's formulas come from. New: `docs/DESIGN.md`.
- One test in `tests/test_repo.py` now looks for email addresses, home folders and links to private Claude pages in what a
  page takes. It used to look for a list of names. No test was removed.

## 0.3.0 (Dec 22, 2026)
Fixes and additions after a code review and a design review of 0.2.0.

**Breaking: what a page has to change**
- `web/sun.js`: Pacific time now means Los Angeles. It used to mean the city that the first page was made for. A page
  made for one place names it: `setSunPlaces({ "America/Los_Angeles": [47.61, -122.33] })` is Seattle.
- `PrintCopy.copyHtml()` gives a promise, because it now fetches the pictures. `PrintCopy.save()` is called as before.
- `rewrite_asset_refs` stops the build when a link into `assets/` can't be carried. It used to leave the link, and the
  picture was missing on the phone. `strict=False` brings the old behavior back.
- `python/artplace.py` is called as `artplace.main(masks=..., backdrops=..., ...)`. A script that still runs its source
  with settings written over it stops and says why.
- `packart.py` stops on a picture that isn't a WebP or is too large for one file. It used to leave out the first kind.

**New**
- `pagekit.packs_html`, `read_pictures`, `missing_pictures`, `leftover_asset_refs` and `write_page`: the end of a page
  build, which each page used to write for itself.
- `python/pin.py`: copy a kit into a page's repository, record exactly what was copied, and check it later.
- `kit.json`: the files a page takes. `fonts/sets.json`: the font sets, so a page can keep one of its own.
- `example/`: a small page built with every web piece.

**Fixed: the picture loader**
- Each art pack opens as soon as it arrives. It used to wait for the whole page, so on a slow connection the first
  pictures came last. A page gets this from the new loader alone: how it writes its packs doesn't have to change.
- `ready()` always runs, and says whether the pack was fine, damaged or not there. One part of a page failing no longer
  stops the parts behind it.
- Changing `data-a` changes the picture, and takes the old one away when there is no new one. A name no pack has, a
  damaged picture and a damaged pack are each named in the console. New: `status()` and `data()`.
- Browsers that refuse blob pictures are handled on pages whose pictures come only from `Assets.add`.

**Fixed: the printable copy**
- It carries the pack pictures, what was typed, ticked and chosen, and canvas drawings. Passwords are left out.
- Dark pages print dark words on white. Bars, dots and pictures without words stay as the page has them, words over a
  picture get a white edge, and custom checkboxes print as plain ones. `ink: false` leaves every color to the page.
- Parts of the page that fade in are all there when it prints.
- It has a "Print this page" button, and prints by itself only the first time it is opened.
- Frames, `on...` handlers, `javascript:` links and page refreshes stay out of it.

**Fixed: the sun**
- Every time zone a device can report has a place (IANA 2026f). It used to know 106, and was up to five and a
  half hours out in some of the others. Times are within about 5 minutes of a separate calculation.
- The hour after midnight in summer time belongs to the right day.
- `sunDay(date, { lat, lon })` gives the sun at a place the page already knows.

**Fixed: the build and picture tools**
- A feature file without a last line break can't swallow the start of the next one.
- Picture links with quotes, hyphens, `./` or spaces around them are all carried. Links that can't be (a name with a space
  in it, another type of picture, a link that a script makes) stop the build by name.
- The art placer reads every way of writing the page's picture list, and stops if it can't, so pictures already placed
  can't be lost. It keeps code after the list, and writes the page whole or not at all.
- It turns photos the right way up, keeps their colors true, and warns about see-through or small backdrops.
- Icons keep the paint set on the `<svg>` itself, other drawing sizes are fitted, and groups and polygons are allowed.
- `packart.py` reads everything before it replaces anything, and removes only its own files.

**Fixed: the words**
- `docs/FIELD_NOTES.md`: brought up to date.
- The fonts' copyright lines and the whole license come with them.

## 0.2.0 (Dec 13, 2026)
- `web/printcopy.js`, `python/artplace.py` and `docs/FIELD_NOTES.md`.

## 0.1.0 (Dec 12, 2026)
- First version: the picture loader, the sun, the fonts, and the build helpers.
