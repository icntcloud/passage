# Charter home base — an optional portfolio front door

*For charter captains using `passage` to give guests trip journals. If you're
journaling your own private trips, you can ignore this file.*

`passage` makes one thing beautifully: **a journal of a single trip**. If you run
charters, each trip you sail becomes one of these — a keepsake you hand your
guests. A **home base** is the optional layer *on top*: an evergreen, public
front door for your charter business that ties those journals together. The
journals are the proof; the home base is the storefront.

**You don't need this to start.** Build it once you've made a couple of trip
journals worth showing off — an empty portfolio isn't worth much.

## What goes on it

Four parts, all static, same no-build ethos as the rest of `passage`:

1. **The pitch / about** — you and your boat. Who you are, the vessel (make,
   size, what she's like aboard), and what chartering with you actually feels
   like. A few strong photos.
2. **A cruising-area guide** — your "Know Before You Go" page, grown up: the best
   stops, anchorages, marinas, and places to eat in the waters you sail, and what
   guests should know before they come. This is your local expertise — it's what
   makes the site genuinely useful (and findable in search).
3. **Voyages — a portfolio index** — a simple grid linking out to *selected*
   per-charter journals. Your real charters sell the next ones; a guest reading
   last month's trip is your best brochure.
4. **A light contact line** — how to reach you. (No booking system — keep it
   simple: an email link or a small form.)

## Privacy: keepsake vs. marketing

This is the one real tension, and `passage` already handles it:

- **Each guest journal stays private by default** (the PIN gate) — it's their
  keepsake.
- **You publish *selected* journals to Voyages with the guests' OK.** A published
  journal is public; the rest stay gated.
- The **home base itself is public** — it's your front door. (Make a site public
  by deleting `middleware.js`, `api/`, and `login.html`, or just ask Claude to
  "make this site public.")

## How to build it (when you're ready)

It's a thin layer — a static landing page plus an index — and you don't write
code. Two clean ways:

- **One site, extra page:** add a `home` / `voyages` page to a `passage` site and
  link your journals.
- **A small separate hub** that links out to each journal's URL (each journal
  stays its own `passage` deploy).

Either way, open the project in Claude and describe it in plain English:

> *"Build me a charter home-base page — a pitch for me and my boat, a cruising
> guide for [your area], and a Voyages index linking these trip journals: [URLs]."*

Claude scaffolds it in the same style as the journals.

---

*This pattern was sketched for a working charter captain. It's documented here as
a ready-to-build path rather than shipped as empty scaffolding, because a home
base needs **your** real content — and real journals to point at. Build it on
demand.*
