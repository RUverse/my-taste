# MyTaste website

The landing page for MyTaste: a static site with no build step and no dependencies.

- `index.html` — the hero ("My" with the `.taste` wordmark, a short header, and two buttons),
  the top bar, and one `<article class="page">` per page: Watch, Play, Listen, Taste
  collections, For you, Self-host, and Sign in. A page is a heading beside hanging columns of covers,
  then numbered sections (`<section class="sec" data-index="…">`), each with a title, a
  paragraph, and a piece of the app's interface drawn in HTML and CSS: poster rows, the
  services panel, the player, the Save to popover, the `.taste` manifest, and so on.
- `styles.css` — layout, the curtain transition, the interface pieces, and the light and dark
  themes, which follow the OS setting.
- `main.js` — draws the background bands, nudges the bands closest to the cursor, opens pages from the URL hash (`#watch`, `#taste-collections`, …), lists the open
  page's sections under the small logo, and sends the waitlist form.
- `art/` — posters, game covers, album covers, one backdrop, and service logos as small WebP
  files (300 px wide; see [Art](#art)).
- `fonts/` — Space Grotesk (latin subset, SIL Open Font License, see `fonts/OFL.txt`).
- `favicon.svg` — the icon.
- `robots.txt`, `sitemap.xml`, `llms.txt`, `og.jpg` — how the site is found and shared (see
  [Being found](#being-found)).

## How it works

The background is a set of semi-transparent vertical rectangles whose overlaps make the
banding; their layout is seeded, so it is the same on every visit, and their sizes are in
pixels, so phones show fewer rectangles rather than narrower ones. The rectangles crossing
the hero sit in front of it except the few nearest its middle, so the logo and its text stand
among them; only the two buttons sit in front of them all, so the bands' shadows don't stripe
them. Each band darkens towards its left side like a shadow, and they hang from just under the
top bar with slanted top edges, like a curtain. The landing view carries no pictures.

The "My" is an SVG whose gradient turns slowly around the colour wheel and glows in the same
colour. The page accent (`--accent`: the header's second line, section numbers, tags) follows
the same hue. The animation is stepped, so the page restyles only a few times a second.

Opening a page sweeps more rectangles in from the right like a curtain until the hero is
hidden, ending with a solid sheet. Every page carries the sheet's colour and shadow itself,
and the pages are a stack in the order of the menu: each lies on top of the pages to its
left. From the home view a page rides in with the sheet. Opening a page further right slides
it in over the one being left, which waits underneath until it is covered; opening one
further left slides the page being left away to the right and uncovers it. At the same time a few opaque rectangles
in the top-left corner slide off the screen, uncovering a small copy of the logo that was
behind them all along (`--dock-*` in `styles.css`) and, under it, the list of the page's
sections. The page scrolls on its own layer over the curtain; the list marks the section in
view, and its links scroll to a section and put it in the address (`#watch-player`), so a
section can be linked to. Rows of covers run off the right edge and can be swiped along.
Closed pages are not rendered, so their pictures are fetched only when a page is opened.
Escape, the browser's back button, or a click on the small logo returns home. Addresses from
the earlier site (`#media-server`, `#share-collections`, `#login`) open the page that
replaced them.

`prefers-reduced-motion` turns off the hue cycle, the cursor effect, and the slides. Without
JavaScript the pages are plain sections below the hero.

## What is real and what is planned

The pages describe the app as it is, with two kinds of exception, each marked on the page:

- **Coming next** (the tag on "For your agents" and "For other people" under Taste
  collections): handing a collection to an agent or a friend as a `.taste` file. Remove a tag
  when its feature is in `dev`.
- **On the roadmap** (the tag on the For you page): finding what to watch, play, or hear next
  from your taste. Nothing on that page is built; it shows what the feature should be, and
  `docs/taste-discovery.md` is its plan. The landing header ("Your taste finds what's next")
  refers to it as well.

## Being found

What MyTaste is, in the words people search for ("open-source Plex alternative",
"self-hosted"), is said in these places. Keep them in step with each other and with the pages:

- `<title>` and the `description` meta tag in `index.html`: what a search result shows.
- The `og:` and `twitter:` meta tags and `og.jpg`: how a shared link looks. The picture is the
  landing view at 1200×630 in dark mode with reduced motion, so the logo has its first colour;
  take it again when the landing view changes.
- The `application/ld+json` block in `index.html`: the same facts as structured data
  (`SoftwareApplication`: free, MIT, self-hosted).
- The Self-host page's "Coming from Plex or Jellyfin" section: the comparison in plain sight,
  including what MyTaste does not do. A claim made only in meta tags would be hidden text.
- `llms.txt`: a plain-text summary for language models and their crawlers, following the
  llmstxt.org proposal. It lists what is built, what is not, and what is planned.
- `sitemap.xml` and `robots.txt`: one address, because the pages are sections of one document
  opened by its hash. A sitemap lists addresses, not keywords. Update `lastmod` when the
  content changes.

The absolute addresses in these files assume the site is served at `https://mytaste.cc/`.

## Waitlist

The form on the Sign in page posts JSON to the MyTaste Hub
(`https://hub.mytaste.cc/api/waitlist`, the form's `action`), which keeps the list; the hub
only accepts it from `mytaste.cc` and `www.mytaste.cc`. The answers' values must match the
ones the hub accepts: `audience` is one of `me`, `household`, `friends`, `community`, and
`interests` a list drawn from `streaming`, `library`, `games`, `music`, `articles`,
`sharing`. To try the form locally, run a hub with `HUB_WAITLIST_ORIGINS` set to the
preview's address and point the `action` at it.

## Art

The pictures in `art/` illustrate the interface with well-known titles; they are not covered
by the repository's licence and belong to their owners. Posters, the backdrop, and service
logos come from [TMDB](https://www.themoviedb.org/), game covers from Steam, and album covers
from the [Cover Art Archive](https://coverartarchive.org/). Each page's footer carries the
credit. File names are short keys: plain for films and series, `g_` for games, `a_` for
albums, `svc_` for services, and `bd_` for backdrops. The names, years, ratings, and playtimes
shown beside them are examples, never a real library or account.

To add a picture, save it as WebP at the same size as its neighbours (300×450 for posters and
game covers, 320×320 for albums) and reference it from `index.html`. Delete pictures that are
no longer referenced.

## Preview

```bash
python3 -m http.server -d site 4173
```

Then open <http://127.0.0.1:4173>. Any static host can serve the folder as is; keep the asset
paths relative so it also works from a subdirectory.

## Releasing a change

The host serves `styles.css` and `main.js` with a cache lifetime of several hours, and
`index.html` with none. So whenever either file changes, raise the `?v=` number on both links
in `index.html`; otherwise visitors get the new page with the old styles or script.

## Checks

```bash
node --check site/main.js
```

For visual changes, look at the landing view and every page at desktop, tablet, and phone
widths in both light and dark OS themes, with and without reduced motion, and once with
JavaScript turned off.
