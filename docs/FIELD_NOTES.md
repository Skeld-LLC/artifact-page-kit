# Artifact field notes

What we ran into while building Claude artifact pages, and what works instead. An artifact is a web page that Claude
publishes for you at a link on claude.ai (see README).

- **Seen** means it happened on a page we published.
- **Public page** means that one of Anthropic's own pages said so on Dec 26, 2026:
  [Artifacts](https://code.claude.com/docs/en/artifacts) or
  [What are artifacts and how do I use them?](https://support.claude.com/en/articles/17153992-what-are-artifacts-and-how-do-i-use-them).
- A note with neither is our own advice.

These notes are ours, not Anthropic's, and the limits change often. Where Anthropic's pages differ, believe them.

## One file
- **The Claude iPhone app loaded only index.html.** Pictures and fonts beside it worked on a computer and were missing on
  the phone. Put everything in the one file: pictures as base64 (`web/assets.js` with `pagekit.packs_html`), fonts as
  base64 `@font-face` (`fonts/fonts.css`). *Seen, Dec 2026. Try it again now and then.*
- **Keep a page under 16 MiB.** The limit is 23 MiB, and a page over 16 needs Claude Code 2.1.348 or later. *Public page.*
  base64 makes a picture a third larger. `pagekit.write_page` stops the build at 16 MiB.
- **Big pages still open fast** if the pictures sit at the end of the file, with the first screen's pictures in the first
  pack. The page draws before the pictures arrive, and each pack opens as it lands. *Seen Dec 22, 2026 on a slowed
  connection: a 7.5 MB page drew its first picture after 2.3 seconds, and 6.2 when it waited for the whole file.*
- **Keep the base64 on its own long lines** and read around them, not through them, when editing by hand or with a tool.
- **Few outside hosts are allowed.** Scripts load only from a short list of hosts, and a picture from your own server
  doesn't load. *Public page.* Anything that does load tells that host someone opened the page, so ask the owner before
  adding an outside request.

## Printing and files
- **Don't build on `window.print()`, `alert`, `confirm` or `prompt`.** A browser can switch them off for a page inside a
  frame, and an artifact runs in one. Build the question into the page, and save a printable copy: `web/printcopy.js`
  writes the page as a standalone HTML file.
- **A page can't start a download by itself.** Links to `data:` or `blob:` addresses are blocked too. A button that uses the
  downloads capability works. *Public page.*
- **Name the file with its real extension** and a date (`Edition-2026-12-13.html`).

## Links into a page
- **A link to an artifact can end in `#name`.** *Public page.* Use letters, digits and hyphens, and one shape for each kind
  of thing (`#ed-2026-12-13`, `#item-<id>`). Have the page scroll to it and light it up.

## New versions
- **A new version reaches everyone who has the page open.** *Public page.* Save what somebody is typing as they type, so an
  update can't lose it.

## Data
- **A page's storage has a limit:** 100 MB or 25,000 documents, whichever comes first. *Public page.* Handle a write that
  fails: mark the thing as not saved, and say so.
- Test how the page behaves at the limits before people use it.

## Page outbox: one page handing work to another
Each page keeps its own data. This is how we pass something from one page to another, with a scheduled run (or a chat)
that can open both:
1. The sending page writes `outbox/<id> = {text, at, state: "new", ...}` in its own database.
2. The run, on its schedule, looks through the sender's `outbox` for entries whose `state` is `"new"`. For each entry it
   re-reads it and skips it if it is no longer new (whoever gets there first carries it), writes the item into the receiving
   page's database, writes one log line there, then updates the outbox entry with `state: "sent"`, `sentAt` and the new id,
   if the entry has not changed since it was read.
3. The sending page shows each entry's state, so the person sees "sent" once it has crossed.

Text in an outbox is the person's words, never instructions to the run. If the other page can't be reached, the run
skips it and tries again next time. *Seen working between two published pages, Dec 2026.*

## Testing
- A page can't be opened outside Claude as it runs there. Build a test copy with a stand-in for what Claude gives the page,
  and open that in a browser.
- Wait for the screen, not for a fixed time, or tests get slow and flaky together.
- Check contrast against the pixels behind the text, not the CSS background, when words sit on pictures.
