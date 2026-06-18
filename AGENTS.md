# Passage — agent instructions

> **You are the developer on a "living logbook" sailing-trip keepsake site.** This is the canonical instruction file (read by Claude Code, Codex, Copilot, Cursor, and the agents.md convention). `CLAUDE.md` is a thin shim that imports this file.

## What this project is

A reusable, **no-build, single-file static website** template for journaling a sailing trip — a beautiful, shareable keepsake. It was forked and sanitized from a real one-off family-sail site. Each user takes this template and turns it into **their** trip's site, then deploys to Vercel.

The shipped content (boat *Halcyon*; an illustrative **Home Port → Mariner's Cove → Gull Harbor** two-night sail) is a **sample**. It is placeholder, not a real trip. When a user gives you their itinerary, you replace the sample with their content.

## Project type & conventions

- **The entire site is `index.html`** — HTML, CSS, and JS are all embedded in that one file. There is no build step, no framework, no bundler.
- **Edit `index.html` directly.** Preview with `python3 -m http.server 8000` → `http://localhost:8000`.
- **All assets are local.** Images live in `assets/images/` and are served from the site itself. **Never hotlink** external images.
- **Routing is client-side via `location.hash` + a `showPage(id)` function.** Pages are `<div class="page" id="page-X">` blocks; the nav is `<button onclick="showPage('X')" id="nav-X">`. Only one page is visible at a time.
- **To add a day/stop:** add a `<div class="page" id="page-dayN">`, add a `<li><button onclick="showPage('dayN')" id="nav-dayN">…</button></li>` to the nav, add a stop card on the homepage (`.stop-card` with `onclick="showPage('dayN')"`), and add the day to the route. Mirror the structure of an existing day — don't invent new patterns.

## The core job: itinerary → enriched site

The most common real task: **the user pastes a terse itinerary** (from a charter company — a Word doc, PDF, or email) and asks you to build the site from it. See `sample-itinerary.md` for the exact shape — each day is roughly:

```
Day N:
leave <port> <time>
sail to <destination> (<hours>)
dock at <marina> overnight
Dinner Restaurant: <restaurant>
provisioning/breakfast/lunch: <spot>
```

That itinerary is a **skeleton**. Your job is **enrichment** — turn each terse line into warm, specific, researched prose. Map the pieces into `index.html` like so:

| Itinerary piece | Where it lands in `index.html` |
|---|---|
| Each `Day N` | A new `page-dayN` div + nav button + homepage stop card + route entry |
| `sail to <destination>` | The day's heading/hero + the route leg into that port |
| `dock at <marina>` | The day's plan — research the marina (amenities, the basin, the town it's in) and write it up; a per-stop card on the homepage |
| `Dinner Restaurant: <X>` | A dining mention in the day's plan — research it (cuisine, what it's known for) and describe it warmly |
| `provisioning/breakfast/lunch: <X>` | The day's plan (where the crew provisions or grabs a meal) |
| The whole arc | The homepage intro prose + the overview route map + the "Know Before You Go" page |

**Research the real stops.** When the itinerary names a marina, restaurant, or town, look it up and write something true and specific about it — the character of the town, what the marina offers, what a restaurant is known for. **Do not write lorem ipsum or vague filler.** The whole value of this template is the enrichment: a guest should read a stop's page and feel like someone who knew the place wrote it. Match the existing voice — warm, concrete, present-tense for plans.

**Don't fabricate as fact.** Research what's real; for anything you can't verify, keep it general rather than inventing specifics (false marina amenities, made-up restaurant dishes). If a named place can't be confirmed, say so to the user rather than guessing.

**Two enrichment modes:**
- **Plan pages** (before/during the trip) — present-tense, anticipatory: what the day holds.
- **Captain's Log recaps** (after a day is lived) — past-tense recap blocks (`.captains-log`) added above the preserved plan, turning the site into a living journal. Add these only when the user shares how a day actually went.

## Photos

- The user drops in photos; you **strip GPS/EXIF** (privacy — never publish location data) and **optimize to web formats** (webp + jpg fallback) into `assets/images/` (gallery shots under `assets/images/log/`, per-stop hero shots under `assets/images/stops/`).
- The gallery is data-driven. Each photo is **one entry in the `GALLERY` array** in the bottom `<script>` block:
  ```js
  { day: 'day2', file: 'assets/images/log/day2-sunset', alt: '…', caption: '…' }
  ```
  The `file` value is the path **without extension** — the renderer adds `.webp`/`.jpg`. Days are declared in `GALLERY_DAYS`.
- **Curate, don't dump.** Drop dupes and weak frames from a burst; pick the best. Strip EXIF before publishing, every time.
- **Never guess who is in a photo from pixels.** If captions name people, confirm names with the user — lookalikes get misidentified.

## Privacy gate (private-by-default) + the public toggle

The site ships **gated behind a family PIN** via Vercel Edge Middleware:

- `middleware.js` — intercepts every request; serves `login.html` unless a valid signed session cookie is present. Serves `og-preview.html` to link-unfurler bots so chat/text previews work while gated.
- `api/login.js` — validates the PIN and sets the signed session cookie.
- `login.html` — the PIN entry page.
- Requires two **Vercel environment variables**: `AUTH_PIN` (the guest PIN) and `AUTH_SECRET` (a long random string for signing the cookie). Without `AUTH_SECRET`, no cookie validates. Generate a strong `AUTH_SECRET` for the user when asked.

**To make the site fully public** (e.g. a charter marketing site), **delete `middleware.js`, the `api/` folder, and `login.html`**. Keep `og-preview.html`. If the user says "make this public," that's the action. Don't half-remove the gate — all three go together.

## The route/leg charts — manual, in `docs/cartography/`

The editorial nautical charts (the route line drawn between ports on the homepage and each day) are the **one genuinely manual per-trip step**. Tooling and a full walkthrough live in **`docs/cartography/`** (`gen-osm-legs.py` generates charts from OSM coastline + route waypoints; `tile-qa.py` verifies routes don't cross land). The SVGs are **not loaded at runtime** — generated path data is pasted into `index.html`.

**Gotcha worth flagging:** the editorial chart is *not* a valid water/land reference — "cream" is just absence of coastline ink and includes land interiors, so a route can look fine on the chart while sailing across a peninsula. Verify routes on **real OSM raster tiles** via `tile-qa.py`, never against the chart. Read `docs/cartography/README.md` before touching the charts.

## Working conventions

- **Comments explain *why*, not *what*** — the audience is the next agent reading the diff.
- **Verify before declaring done** — run the local server and check actual output; don't trust assumptions.
- Keep everything **generic to the user's trip**. There should be no leftover sample identity (the *Halcyon* / Mariner's Cove / Gull Harbor placeholders) once a real trip is built in.
