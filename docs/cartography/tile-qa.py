#!/usr/bin/env python3
"""Route QA against REAL OpenStreetMap raster tiles — the verification half of the cartography
pipeline (gen-osm-legs.py is the generation half). It's the reproducible, automated version of
a "throwaway Leaflet page over real tiles" eyeball check.

WHY THIS EXISTS. The editorial nautical charts draw the coast as navy ink on a cream background
— and "cream" is just *absence of coastline ink*, so it includes the INTERIORS of peninsulas,
not only water. A route verified against the chart (or a lon/lat calibration grid laid over it)
can therefore sail straight across a landmass and look fine. The only sound check is the real
rendered map, where blue = water and tan/green/white = land.

WHAT IT DOES
  1. Downloads OSM standard raster tiles covering a leg's bbox at a zoom, caches them under
     /tmp/tile-qa-cache, and stitches them into one canvas with an exact Web-Mercator
     lon/lat<->pixel transform.
  2. Draws the candidate route (from gen-osm-legs.py's CFG) + numbered waypoints on top and
     saves an annotated PNG you can open and eyeball — the headless equivalent of the Leaflet page.
  3. Auto-classifies every route SEGMENT: samples densely and flags any contiguous run of
     non-water pixels longer than a road/label width as a LAND COLLISION, printing its lon/lat.

OSM Carto water fill is ~#AAD3DF (170,211,223); land ~#F2EFE9, forest ~#ADD19E, beach ~#FFF1BA,
roads white/orange, labels grey/black. A sample point counts as water if any pixel in a 5x5
window (+/-2px) of the sample is water-blue, which bridges thin labels / ferry-dashes / roads over water.

USAGE
  python3 tile-qa.py            # QA all legs at their default zoom
  python3 tile-qa.py leg2 14    # QA one leg (1.. or legN) at an explicit zoom
  python3 tile-qa.py scan W S E N zoom lat_hi lat_lo step   # print water spans by latitude
                                                            # (reads the navigable channel off tiles)
Output PNGs + the collision report land in /tmp/tile-qa-out/. Be considerate of the public OSM
tile server: tiles are cached and fetched with a real User-Agent and a small delay.

Route waypoints are NOT defined here — they live in gen-osm-legs.py's CFG (single source of
truth). This tool imports them so the thing you verify is the thing you generate.
"""
import math, os, time, sys, urllib.request, importlib.util
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = '/tmp/tile-qa-cache'; OUT = '/tmp/tile-qa-out'
os.makedirs(CACHE, exist_ok=True); os.makedirs(OUT, exist_ok=True)
WATER = (170, 211, 223); WATER_TOL = 26
# Set a descriptive User-Agent with your own contact, per the OSM tile usage policy.
UA = 'passage-cartography-qa/1.0 (route water/land verification; contact you@example.com)'

def _load_cfg():
    spec = importlib.util.spec_from_file_location('gen', os.path.join(HERE, 'gen-osm-legs.py'))
    gen = importlib.util.module_from_spec(spec); spec.loader.exec_module(gen)
    return gen

def lonlat_to_pixel(lon, lat, z):
    n = 2 ** z
    return ((lon + 180.0)/360.0*n*256, (1 - math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n*256)

def _tile_xy(lon, lat, z):
    px, py = lonlat_to_pixel(lon, lat, z); return int(px//256), int(py//256)

def _fetch(z, x, y):
    p = f'{CACHE}/{z}_{x}_{y}.png'
    if os.path.exists(p): return p
    sub = 'abc'[(x+y) % 3]
    req = urllib.request.Request(f'https://{sub}.tile.openstreetmap.org/{z}/{x}/{y}.png', headers={'User-Agent': UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r: data = r.read()
            open(p, 'wb').write(data); time.sleep(0.12); return p
        except Exception as e:
            if attempt == 3: print(f'  ! tile {z}/{x}/{y}: {e}', file=sys.stderr); return None
            time.sleep(0.8*(attempt+1))

class Canvas:
    """Stitched OSM-tile canvas for a bbox(W,S,E,N) with lon/lat<->pixel transform."""
    def __init__(self, bbox, zoom):
        self.W,self.S,self.E,self.N = bbox; self.z = zoom
        x0,y0 = _tile_xy(self.W, self.N, zoom); x1,y1 = _tile_xy(self.E, self.S, zoom)
        self.opx, self.opy = x0*256, y0*256
        self.img = Image.new('RGB', ((x1-x0+1)*256, (y1-y0+1)*256), (200,200,200))
        for tx in range(x0, x1+1):
            for ty in range(y0, y1+1):
                f = _fetch(zoom, tx, ty)
                if f: self.img.paste(Image.open(f).convert('RGB'), ((tx-x0)*256, (ty-y0)*256))
        self.px = self.img.load()
        print(f'  canvas z{zoom} {self.img.size[0]}x{self.img.size[1]}px', file=sys.stderr)
    def xy(self, lon, lat):
        gx, gy = lonlat_to_pixel(lon, lat, self.z); return gx-self.opx, gy-self.opy
    def is_water(self, x, y, r=2):
        for dx in range(-r, r+1):
            for dy in range(-r, r+1):
                xi, yi = int(x+dx), int(y+dy)
                if 0 <= xi < self.img.size[0] and 0 <= yi < self.img.size[1]:
                    pr,pg,pb = self.px[xi, yi]
                    if (pr-WATER[0])**2+(pg-WATER[1])**2+(pb-WATER[2])**2 <= WATER_TOL**2: return True
        return False

def collisions(cv, a, b):
    ax,ay = cv.xy(*a); bx,by = cv.xy(*b); seglen = math.hypot(bx-ax, by-ay)
    steps = max(2, int(seglen*2)); run = 0; rs = None; hits = []; LAND = 6
    for i in range(steps+1):
        t = i/steps; x = ax+(bx-ax)*t; y = ay+(by-ay)*t
        if cv.is_water(x, y):
            if run*(seglen/steps) > LAND and rs is not None:
                mt = (rs+t)/2; hits.append((a[0]+(b[0]-a[0])*mt, a[1]+(b[1]-a[1])*mt, run*(seglen/steps)))
            run = 0; rs = None
        else:
            if run == 0: rs = t
            run += 1
    if run*(seglen/steps) > LAND and rs is not None:
        mt = (rs+1)/2; hits.append((a[0]+(b[0]-a[0])*mt, a[1]+(b[1]-a[1])*mt, run*(seglen/steps)))
    return hits

def qa_leg(name, wps, bbox, zoom):
    print(f'== {name} (z{zoom}) ==', file=sys.stderr)
    cv = Canvas(bbox, zoom); base = cv.img.convert('RGB'); d = ImageDraw.Draw(base, 'RGBA')
    try: font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 13)
    except Exception: font = ImageFont.load_default()
    pts = [cv.xy(*w) for w in wps]; d.line(pts, fill=(220,20,60,255), width=3, joint='curve')
    found = []
    for i in range(len(wps)-1):
        for (lo,la,px) in collisions(cv, wps[i], wps[i+1]):
            found.append((i, lo, la, px)); hx,hy = cv.xy(lo,la)
            d.line([(hx-7,hy-7),(hx+7,hy+7)], fill=(255,0,0,255), width=3)
            d.line([(hx-7,hy+7),(hx+7,hy-7)], fill=(255,0,0,255), width=3)
    for i,(x,y) in enumerate(pts):
        d.ellipse([x-5,y-5,x+5,y+5], fill=(220,20,60,255), outline=(255,255,255,255), width=2)
        d.text((x+7,y-7), str(i), fill=(0,0,0,255), font=font)
    out = f'{OUT}/{name}.png'; base.save(out)
    if found:
        print(f'  {len(found)} LAND COLLISION(S) -> {out}', file=sys.stderr)
        for i,lo,la,px in found: print(f'      seg {i}->{i+1}  ({lo:.4f},{la:.4f})  ~{px:.0f}px land', file=sys.stderr)
    else:
        print(f'  CLEAR — all segments on water -> {out}', file=sys.stderr)
    return found

# bbox per leg for QA framing (a touch wider than the chart bbox so the route has margin).
# Keyed by legnum — add an entry for each leg you define in gen-osm-legs.py's CFG. These are
# SAMPLE values for the template's placeholder legs; replace them with your real leg extents.
QA_BBOX = {1:(-70.96,42.26,-70.70,42.41), 2:(-70.83,42.27,-70.59,42.42)}
QA_ZOOM = {1:13, 2:13}

def water_spans(cv, lat, lon0, lon1, step=0.0008):
    spans=[]; inrun=False; a=None; lon=lon0
    while lon <= lon1:
        x,y = cv.xy(lon, lat); w = cv.is_water(x, y, r=1)
        if w and not inrun: inrun=True; a=lon
        elif not w and inrun: inrun=False; spans.append((a, lon-step))
        lon += step
    if inrun: spans.append((a, lon1))
    return spans

if __name__ == '__main__':
    a = sys.argv
    if len(a) > 1 and a[1] == 'scan':
        bbox = (float(a[2]),float(a[3]),float(a[4]),float(a[5])); cv = Canvas(bbox, int(a[6]))
        lat = float(a[7]); lo = float(a[8]); st = float(a[9])
        while lat >= lo-1e-9:
            sp = [(x,y) for x,y in water_spans(cv, lat, bbox[0], bbox[2]) if y-x >= 0.004]
            print(f'{lat:.3f}  '+'  '.join(f'[{x:.3f},{y:.3f}]' for x,y in sp), file=sys.stderr); lat -= st
        sys.exit()
    gen = _load_cfg(); legs = {c['legnum']: c for c in gen.CFG.values()}
    want = sorted(legs)   # all legs defined in CFG, by legnum
    if len(a) > 1 and a[1] != 'all':
        want = [int(a[1].replace('leg',''))]
    z_over = int(a[2]) if len(a) > 2 else None
    for n in want:
        c = legs[n]; qa_leg(f'leg{n}', c['route'], QA_BBOX[n], z_over or QA_ZOOM[n])
