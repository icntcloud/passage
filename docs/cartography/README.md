# Cartography

The generate/verify toolchain for the editorial nautical charts in `index.html`, plus the
reference SVG output. Two committed scripts do the work:

- **`gen-osm-legs.py`** — generates every chart (the per-leg "Today's Sail" + modal charts and
  the homepage/recap overview) from a single OpenStreetMap coastline fetch.
- **`tile-qa.py`** — verifies each route's waypoints against real OSM raster tiles before they're
  trusted, so a route can't quietly cross land.

The generated SVGs are **not loaded at runtime** — their path data is pasted into `index.html`
after generation. The reference SVGs are committed for future tweaks and regeneration reference.

> **Template note.** The trip data shipped here is a fictional SAMPLE (boat "Halcyon", a 2-night
> sail: **Home Port → Mariner's Cove → Gull Harbor**) with **placeholder coordinates**. It won't
> render a meaningful real chart — it exists to show the data shape. Replace the ports, legs, and
> bboxes with your own before generating (see "Defining your own ports & legs" below).

## The one rule: verify routes on REAL OSM tiles, never the chart

**The editorial chart is NOT a valid water/land reference, and neither is a lon/lat grid laid
over it.** The chart draws coast as navy ink on cream, and "cream" is just *absence of coastline
ink* — it includes the **interiors of peninsulas**, not only water. A route checked against the
chart (or a calibration graticule over it) can sail straight across a landmass and look perfectly
fine. This is the single easiest way to ship a wrong route.

The sound check is the **real rendered map**, where blue = water and tan/green/white = land —
automated in **`tile-qa.py`** (see "Route tuning" below). Always QA new or moved waypoints there.

## Source

- **Coastline:** OpenStreetMap, fetched via the Overpass API. Open data (ODbL). OSM carries the
  inner tributaries/inlets that coarser sources (e.g. Natural Earth 10m) lack at chart resolution.
- **Verification (optional):** any authoritative chart for your waters (e.g. the relevant NOAA
  chart) is handy to sanity-check named landmark positions, but the route water/land check is
  done against OSM tiles via `tile-qa.py`.

## Defining your own ports & legs

All trip data lives in **`gen-osm-legs.py`'s `CFG`** (single source of truth — `tile-qa.py`
imports it). To adapt the template to your trip:

1. **Set your ports.** Near the top of `gen-osm-legs.py`, inside the
   `─── REPLACE THIS with your own trip ───` block, define each port as `(longitude, latitude)`.
   Find lon/lat on any map. Put each port marker just *off* its dock in **open water** so the
   route departs/arrives on water (not on the coastline) at chart scale.
2. **Define each leg** as a `CFG` entry. Keep the data structure identical to the sample:
   - `legnum` — 1, 2, 3, … in voyage order.
   - `bbox=(W,S,E,N)` — the chart extent for that leg (a touch wider than the route).
   - `tol` / `minlen` — Douglas-Peucker simplification tolerance and minimum segment length
     (degrees). Higher = coarser/cleaner coast.
   - `title` — accessible `<title>` text for the chart.
   - `route` — the ordered list of `(lon, lat)` waypoints. Intermediate waypoints keep the
     smoothed route line in open water around points/peninsulas.
   - `start` / `end` — `((lon,lat), 'Label')` for the leg's endpoints.
   - `bridge` — `((lon,lat),(lon,lat))` to draw a bridge crossing, or `None`.
   - `landmarks` / `waters` — labels: `((lon,lat), 'Text', anchor)` where anchor is
     `'start' | 'middle' | 'end'`.
   - `markers` — the (typically four) coordinates that get numbered callouts in the modal chart.
3. **Set the overview.** Update the `OVERVIEW` bbox to frame all your legs tightly, and the
   `OV_STOPS` / `OV_WATERS` lists to label the overview map. Side `'L'`/`'R'` places each stop
   label left/right.
4. **Add QA framing.** In `tile-qa.py`, add a `QA_BBOX` and `QA_ZOOM` entry per `legnum`.

## Running the generator

1. **Fetch the OSM coastline** for the whole region your trip covers, as the union of all leg
   bboxes plus the overview bbox. Overpass uses **`S,W,N,E`** ordering:

   ```bash
   curl -s -A "passage-cartography/1.0" \
     --data-urlencode 'data=[out:xml][timeout:240];way["natural"="coastline"](<S>,<W>,<N>,<E>);(._;>;);out body;' \
     https://overpass-api.de/api/interpreter -o coast.osm
   ```

   (`coast.osm` is a large regenerable artifact — gitignore it.)

2. **Generate** the charts:

   ```bash
   python3 gen-osm-legs.py coast.osm
   ```

From one fetch the script clips, Douglas-Peucker–simplifies, and projects (equirectangular,
longitude scaled by cos(mid-latitude), aspect preserved) into the 280×180 chart in one pass —
so each leg's **route line and coastline share one projection** (no drift). For each leg it
stamps the route, markers, place/landmark/water labels, compass, and scale bar, emitting:

- the standalone **reference SVG** (committed here, coast only) — `docs/cartography/<leg>.svg`;
- the inline **"Today's Sail" snippet** → `/tmp/<leg>.inpage.svg`;
- the **modal snippet** (numbered 1–4 callout markers) → `/tmp/<leg>.modal.svg`.

It also regenerates the **whole overview** shared by the homepage (`.voyage-overview`, dashed
"planned" legs) and the recap (`.voyage-complete`, solid "complete" legs) — not just the coast.
`gen_overview()` projects the overview frame (cos-lat, tight on the route extent), re-threads
every leg, places the stop markers + labels, parks the compass in an empty margin, and puts the
scale bar + caption along the bottom. It emits three paste-ready files: `/tmp/overview-symbol.svg`
(the `#lc-bay-master` coast `<g>` + faint depth contours), `/tmp/overview-home.svg`, and
`/tmp/overview-recap.svg`. The overview is simplified coarser (higher `tol`/`minlen`) than the
per-leg charts — at whole-region zoom, fine inlet detail would clutter behind the place labels.

### Bounding-box ordering to watch

- **Overpass API** uses `S,W,N,E` ordering.
- **`CFG` bboxes** (and `QA_BBOX`) use `W,S,E,N` ordering.

Pasting one ordering into the other will silently produce empty results.

### Route tuning — verify on REAL OSM tiles (`tile-qa.py`)

(See "The one rule" above for *why*.) `tile-qa.py` downloads OSM standard raster tiles for a
leg's bbox, stitches them with an exact Web-Mercator transform, draws the candidate route on
top (→ an annotated PNG you open and eyeball), and **classifies every segment** by pixel colour,
flagging any contiguous run of non-water longer than a road/label as a land collision. It reads
the route waypoints from `gen-osm-legs.py`'s `CFG`, so what you verify is what you generate.

```
python3 tile-qa.py            # QA all legs        -> /tmp/tile-qa-out/*.png + collision report
python3 tile-qa.py leg2 14    # one leg at an explicit zoom
python3 tile-qa.py scan <W> <S> <E> <N> <zoom> <lat_hi> <lat_lo> <step>   # water spans by latitude
```

Workflow: run `tile-qa.py`, open the PNG, read the navigable channel (the `scan` mode prints the
clear-water lon intervals at each latitude), nudge the `CFG` waypoints until every segment is
CLEAR, then regenerate with `gen-osm-legs.py`. Set a descriptive `User-Agent` with your own
contact in `tile-qa.py` (`UA = …`), per the OSM tile usage policy; tiles are cached and fetched
with a small delay to be considerate of the public tile server.

> At the **schematic** chart scale the route is a smoothed Bézier over a heavily simplified
> coast, so sub-pixel touches at a dock are expected and fine; `tile-qa.py` verifies the
> *waypoints + straight segments* on full-resolution tiles, which is the real test.

Label legibility over the dense coast comes from a cream `paint-order` halo on
`.lc-place` / `.lc-landmark` / `.lc-water` / `.lc-caption` in the site's stylesheet.

### Pasting into `index.html`

- **Per-leg:** replace the whole inline `<svg aria-labelledby="leg-N-title">` (with
  `/tmp/<leg>.inpage.svg`) and the modal-chart `<svg aria-label="Day N …">` (with
  `/tmp/<leg>.modal.svg`). For a route-only fix, swap just the `<path class="lc-path">` and any
  moved markers, and leave the approved coast untouched.
- **Overview:** replace the `#lc-bay-master` symbol inner (coast `<g>` + depth contours) with
  `/tmp/overview-symbol.svg`, the `.voyage-overview` svg with `/tmp/overview-home.svg`, and the
  `.voyage-complete` svg with `/tmp/overview-recap.svg`. The three share the projection, so
  regenerate and paste them together.

## Notes

- OSM treats every small island and inlet as a separate `<way>`, so per-leg files can contain
  many tens to a few hundred `<path>` elements rather than a single coastline path. This is
  expected — the high path count reflects inner tributary/inlet detail. The inline charts
  re-simplify aggressively at paste-in time to fit page-weight budgets.
- File sizes scale with that path count (commonly a few KB to a few tens of KB per file).
