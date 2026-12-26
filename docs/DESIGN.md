# Design

Why the kit works the way it does. Each part says what was chosen, why, and what was tried and dropped. The limits known
today are at the end.

## A page keeps its own copy of the kit

A page pins the kit under `vendor/skeld/` with the sha256 of every file (`python/pin.py`). Nothing is fetched when the page
is built or when it runs. A page has to build the same file next year, and it must send nothing to an outside service.

`pin.py` refuses a checkout with changes that aren't committed, because such a copy could not be found again. It also
refuses to overwrite a copy that was changed by hand, because that change would be lost.

## Files that go into a page as they are carry no license notice

`web/*.js` have no notice at their top. A page embeds them whole, and their sha256 is in `tests/golden.json`,
so that a change to one is always on purpose. README and NOTICE say which license they are under.

The fonts are the exception. `fonts/fonts.css` starts with the fonts' copyright lines and the name of their license,
because the SIL Open Font License asks for the copyright in every copy, and a built page is a copy.

## A picture that can't be carried stops the build

`rewrite_asset_refs`, `read_pictures`, `write_page` and `packart.py` stop and name the file. They used to skip it, and then
the picture was missing on the phone without a word. `strict=False` is there for a page that means it.

## A pack has arrived once anything follows it

The loader opens an art pack as soon as the browser has put something after it in the page. A line break is enough. No
marker element is needed, so pages that write their packs by hand get early pictures without a change.

The first loader waited for the whole page. On one page of 7.5 MB and a slowed connection the first picture then came after
6.2 seconds. Opening each pack as it lands brought that to 2.3 seconds.

## One city for each time zone

The sun needs a place, and asking for the person's location needs a permission. The device's time zone names a city, and
that is close enough for the light on a page.

The table comes from the IANA time zone database, which gives one place for each zone. For about 100 zone names
`data/sun_cities.json` has its own coordinates, and those win. Most are the same city, put at its center. Three are another
city on purpose: Delhi for India, Quito for Ecuador and Denpasar for central Indonesia.

Pacific time is Los Angeles. The clock alone can't tell Seattle from Los Angeles, so a page made for people in one city says
so with `setSunPlaces`, and `sunDay` takes a place for a page that knows where someone is that day.

## The printable copy prints dark on white, and has a button

A dark page used to print pale words on white paper. The copy now sets dark ink for paper only. On the screen it looks like
the page. A page with print styles of its own turns that off with `ink: false`. The copy prints by itself the first time it
is opened, and its "Print this page" button is there for the next time.

- A bar, a dot or a picture without words is left as the page has it, so nothing that means something goes missing. A tall
  layer behind words counts as their background and is left out.
- Words over a picture print dark with a thin white edge. Keeping the page's own color there would fail where the page
  relies on a shade over the picture, since paper leaves that shade out. A white box behind the words would cover part of
  the picture. The edge is an outline, because a PDF writes the words again for every text shadow.
- A see-through `::before` or `::after` over words, such as a sheen, is left out. Chrome paints white where it leaves out a
  background, so a sheen would blank the words under it. A see-through element is left alone: leaving those out was tried,
  and on a real page it let a dark picture through onto the paper.
- On paper every animation is at its end, with `ink: false` too, because the copy prints soon after it opens.
- Custom checkboxes and radio buttons print as the browser's own, because paper leaves out the color that showed the
  difference between on and off.
- What is typed in a password box, scripts and frames are never carried.

One test used to compare the copy, letter for letter, with the code it was first taken from. That code lost the pictures and
what was typed, so matching it was no longer the goal. The tests now open the copy as its own file and check what a person
would see.

## Known limits

- Everyone in a time zone gets the same sun. Far from the zone's city the times can be off by an hour or more.
- Old zone names that the database has merged into another zone get that zone's city. America/Montreal gets Toronto's sun,
  and Atlantic/Jan_Mayen gets Berlin's.
- The sun's times are good to about 6 minutes in most places. North of the Arctic Circle they can be off by up to an hour
  on days close to the start or end of the polar night. In polar regions a day without a sunrise comes out as 0 hours of sun, and one
  without a sunset as 24.
- An art pack is held as text until the browser is past it. A picture as base64 is a third larger than its file.
- The printable copy keeps canvas drawings and SVG shapes in their own colors, so pale ones stay pale on paper.
- `python/fontfaces.py` reads the npm packages of Fontsource 5. Version 6 lays its files out another way, and the tool stops
  there (tried with 6.0.0 on Dec 26, 2026).
- The browser tests run in Chrome. This version was not tried in Safari, Firefox, the Claude iPhone app or on a real
  printer.
- The limits of artifact pages change often. `docs/FIELD_NOTES.md` says which notes come from Anthropic's public pages, read
  on Dec 26, 2026.
