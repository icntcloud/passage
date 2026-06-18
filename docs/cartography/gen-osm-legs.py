#!/usr/bin/env python3
"""Regenerate the per-leg nautical charts + the homepage/recap master coast from OSM.

This is the reproducible chart pipeline (see README.md). Source data is the OSM coastline;
the clip / simplify / project steps are done here in plain Python so the route and coastline
share one projection and the output drops straight into index.html. It emits, per leg: a
standalone reference SVG (coast only), an inline "Today's Sail" chart snippet, and a modal
snippet (numbered callouts) — plus the shared overview coast used by the homepage and recap.

USAGE
  1. Fetch OSM coastline for the WHOLE region your trip covers (S,W,N,E ordering for Overpass).
     The bbox should be the union of all your leg extents plus the overview extent:
       curl -s -A "passage-cartography/1.0" \
         --data-urlencode 'data=[out:xml][timeout:240];way["natural"="coastline"]\
(<S>,<W>,<N>,<E>);(._;>;);out body;' \
         https://overpass-api.de/api/interpreter -o coast.osm
  2. python3 gen-osm-legs.py coast.osm
       -> writes reference SVGs (one per leg, *.svg) here, and to /tmp: per-leg inline
          chart snippets (.inpage.svg), per-leg modal snippets (.modal.svg, numbered
          callouts), and the master overview coast (overview-coast.svg). Paste each into
          index.html: inpage -> the day-page "Today's Sail" svg; modal -> the matching
          <template id="leg-modal-day-N"> chart; overview-coast -> the #lc-bay-master symbol.

Per-leg projection: equirectangular, longitude scaled by cos(mid-lat), aspect preserved,
fit into the 280x180 chart viewBox. The overview uses the SAME equirectangular cos-lat
projection (overview_projector()) fit to its own OVERVIEW bbox/area. Bbox table is in README.md.
"""
import xml.etree.ElementTree as ET, math, sys

AREA = (8, 14, 272, 168)   # drawable rect inside the 280x180 chart viewBox

# ─── REPLACE THIS with your own trip ───────────────────────────────────────────
# Define each port as (longitude, latitude) and each leg's route as a list of
# waypoints. These SAMPLE coordinates are PLACEHOLDERS for the fictional template
# trip (boat "Halcyon", a 2-night sail: Home Port -> Mariner's Cove -> Gull Harbor)
# — swap in your real ports' lon/lat (find them on a map) before generating. The
# placeholder values below won't render a meaningful real chart; they exist to show
# the data SHAPE to fill in.
#
# Port markers sit just off their docks in open water so the route departs/arrives
# on water (not on the coastline) at chart scale. Verify every waypoint sits on real
# OSM water raster (blue) and every route SEGMENT is clear of land via the tile-QA
# harness (tile-qa.py / README "Route tuning") — NEVER against the editorial chart,
# whose blank "cream" includes land interiors, not only water.
HOMEPORT=(-70.900,42.350); MARINERSCOVE=(-70.760,42.300); GULLHARBOR=(-70.640,42.380)
# Intermediate named landmarks along the route (lighthouses, points, etc.).
NORTHPOINT=(-70.830,42.330); GULLROCK=(-70.700,42.350)

CFG = {
 'leg-1-homeport-marinerscove': dict(
    legnum=1, bbox=(-70.95,42.27,-70.71,42.40), tol=0.0016, minlen=0.011,
    title='Day 1 sail leg: Home Port to Mariner’s Cove, a coastal reach east along the shore to the cove anchorage.',
    # Sample route: stay in open water off the shore, rounding North Point on the way.
    # Every segment should be verified clear of land on real OSM tiles (tile-QA harness).
    route=[HOMEPORT,(-70.870,42.345),(-70.840,42.335),(-70.810,42.320),(-70.785,42.310),
           MARINERSCOVE],
    start=(HOMEPORT,'Home Port'), end=(MARINERSCOVE,'Mariner’s Cove'),
    bridge=None,
    landmarks=[(NORTHPOINT,'⚐ North Point','start')],
    waters=[((-70.83,42.30),'Open Water','middle'),((-70.93,42.36),'Outer Shore','middle')],
    markers=[HOMEPORT,(-70.840,42.335),(-70.785,42.310),MARINERSCOVE],
 ),
 'leg-2-marinerscove-gullharbor': dict(
    legnum=2, bbox=(-70.82,42.28,-70.60,42.41), tol=0.0017, minlen=0.012,
    title='Day 2 sail leg: Mariner’s Cove to Gull Harbor, a reach northeast past Gull Rock into the harbor.',
    # Sample route: out of the cove, NE across open water past Gull Rock to the harbor.
    route=[MARINERSCOVE,(-70.740,42.310),(-70.715,42.330),(-70.690,42.350),(-70.665,42.370),
           GULLHARBOR],
    start=(MARINERSCOVE,'Mariner’s Cove'), end=(GULLHARBOR,'Gull Harbor'),
    bridge=None,
    landmarks=[(GULLROCK,'⚐ Gull Rock','start')],
    waters=[((-70.70,42.32),'Open Water','middle'),((-70.62,42.39),'Harbor Mouth','end')],
    markers=[MARINERSCOVE,GULLROCK,(-70.690,42.350),GULLHARBOR],
 ),
}
# ─── END trip data ─────────────────────────────────────────────────────────────

# Homepage overview + recap share the #lc-bay-master coast symbol; each consumer draws
# its own routes/markers over it (home dashed "planned", recap solid "complete"). The
# overview frame is tight on the route extent and uses the same cos-lat projection as the
# per-leg charts, with the map centered so a margin holds the compass and the bottom holds
# the scale + caption. We regenerate the WHOLE overview (coast + legs + markers + furniture),
# not just the coast — see gen_overview() and the overview_* helpers below.
OVERVIEW = dict(bbox=(-70.97,42.26,-70.61,42.41), tol=0.0026, minlen=0.024,
                area=(10,9,270,161))   # map rect inside the 280x180 viewBox; bottom 19px = caption/scale
def overview_projector():
    W,S,E,N = OVERVIEW['bbox']; x0,y0,x1,y1 = OVERVIEW['area']
    cosm = math.cos(math.radians((S+N)/2)); gW=(E-W)*cosm; gH=(N-S)
    sc = min((x1-x0)/gW, (y1-y0)/gH)
    ox = x0+((x1-x0)-gW*sc)/2; oy = y0+((y1-y0)-gH*sc)/2
    return (lambda lo,la:(ox+(lo-W)*cosm*sc, oy+(N-la)*sc)), sc

def load_osm(path):
    nodes={}; ways=[]
    for ev,el in ET.iterparse(path, events=('end',)):
        if el.tag=='node': nodes[el.get('id')]=(float(el.get('lon')),float(el.get('lat')))
        elif el.tag=='way':
            ways.append([nd.get('ref') for nd in el.findall('nd')]); el.clear()
    return [[nodes[r] for r in w if r in nodes] for w in ways if len(w)>=2]

def liang_barsky(a,b,W,S,E,N):
    x0,y0=a; x1,y1=b; dx=x1-x0; dy=y1-y0
    p=[-dx,dx,-dy,dy]; q=[x0-W,E-x0,y0-S,N-y0]; u0,u1=0.0,1.0
    for pi,qi in zip(p,q):
        if pi==0:
            if qi<0: return None
        else:
            t=qi/pi
            if pi<0: u0=max(u0,t)
            else: u1=min(u1,t)
    return None if u0>u1 else ((x0+u0*dx,y0+u0*dy),(x0+u1*dx,y0+u1*dy))

def clip(pts,bbox):
    W,S,E,N=bbox; out=[]; cur=[]
    for i in range(len(pts)-1):
        seg=liang_barsky(pts[i],pts[i+1],W,S,E,N)
        if seg is None:
            if len(cur)>=2: out.append(cur)
            cur=[]; continue
        a,b=seg
        if not cur: cur=[a,b]
        elif abs(cur[-1][0]-a[0])<1e-9 and abs(cur[-1][1]-a[1])<1e-9: cur.append(b)
        else:
            if len(cur)>=2: out.append(cur)
            cur=[a,b]
    if len(cur)>=2: out.append(cur)
    return out

def dp(pts,tol):
    if len(pts)<3: return pts
    keep=[False]*len(pts); keep[0]=keep[-1]=True; stack=[(0,len(pts)-1)]
    while stack:
        i,j=stack.pop(); ax,ay=pts[i]; bx,by=pts[j]; dmax=0; idx=-1
        dxa=bx-ax; dya=by-ay; den=math.hypot(dxa,dya) or 1e-12
        for k in range(i+1,j):
            d=abs((pts[k][0]-ax)*dya-(pts[k][1]-ay)*dxa)/den
            if d>dmax: dmax=d; idx=k
        if dmax>tol and idx!=-1:
            keep[idx]=True; stack+=[(i,idx),(idx,j)]
    return [p for p,k in zip(pts,keep) if k]

def plen(p): return sum(math.hypot(p[i+1][0]-p[i][0],p[i+1][1]-p[i][1]) for i in range(len(p)-1))

def projector(bbox):
    W,S,E,N=bbox; x0,y0,x1,y1=AREA; cosm=math.cos(math.radians((S+N)/2))
    gW=(E-W)*cosm; gH=(N-S); sc=min((x1-x0)/gW,(y1-y0)/gH)
    ox=x0+((x1-x0)-gW*sc)/2; oy=y0+((y1-y0)-gH*sc)/2
    return (lambda lo,la:(ox+(lo-W)*cosm*sc, oy+(N-la)*sc)), sc

def coast(polys,bbox,tol,minlen,proj,indent):
    segs=[]
    for poly in polys:
        for sub in clip(poly,bbox):
            if plen(sub)<minlen: continue
            s=dp(sub,tol)
            if len(s)<2: continue
            segs.append((s,plen(sub)))
    segs.sort(key=lambda t:-t[1])
    return [f'{indent}<path d="M '+' L '.join(f'{proj(*p)[0]:.1f},{proj(*p)[1]:.1f}' for p in s)+'"/>' for s,_ in segs]

def route_d(proj,wps):
    P=[proj(*w) for w in wps]; d=f'M {P[0][0]:.1f},{P[0][1]:.1f}'
    for i in range(1,len(P)-1):
        mx,my=(P[i][0]+P[i+1][0])/2,(P[i][1]+P[i+1][1])/2
        d+=f' Q {P[i][0]:.1f},{P[i][1]:.1f} {mx:.1f},{my:.1f}'
    return d+f' L {P[-1][0]:.1f},{P[-1][1]:.1f}'

def scalebar(sc,nm=5):
    px=sc*(nm/60.0)
    return (f'        <g transform="translate({272-px-6:.1f},164)">\n'
            f'          <line x1="0" y1="0" x2="{px:.1f}" y2="0" stroke="#0B2540" stroke-width="0.4"/>\n'
            f'          <line x1="0" y1="-2" x2="0" y2="2" stroke="#0B2540" stroke-width="0.4"/>\n'
            f'          <line x1="{px/2:.1f}" y1="-1.5" x2="{px/2:.1f}" y2="1.5" stroke="#0B2540" stroke-width="0.4"/>\n'
            f'          <line x1="{px:.1f}" y1="-2" x2="{px:.1f}" y2="2" stroke="#0B2540" stroke-width="0.4"/>\n'
            f'          <text x="{px/2:.1f}" y="9" text-anchor="middle" class="lc-landmark">{nm} nm</text>\n        </g>')

def bridge_g(cfg,proj,ind):
    if not cfg['bridge']: return ''
    (a,b)=cfg['bridge']; ax,ay=proj(*a); bx,by=proj(*b)
    return (f'{ind}<g stroke="#0B2540" stroke-width="0.6" stroke-dasharray="2 1.3" opacity="0.75">\n'
            f'{ind}  <line x1="{ax:.1f}" y1="{ay-1.5:.1f}" x2="{bx:.1f}" y2="{by-1.5:.1f}"/>\n'
            f'{ind}  <line x1="{ax:.1f}" y1="{ay+1.5:.1f}" x2="{bx:.1f}" y2="{by+1.5:.1f}"/>\n{ind}</g>\n')

def labels(cfg,proj):
    o=[]; (sl,sn)=cfg['start']; (el,en)=cfg['end']; sx,sy=proj(*sl); ex,ey=proj(*el)
    o.append(f'        <circle cx="{sx:.1f}" cy="{sy:.1f}" r="2.5" class="lc-marker"/>')
    o.append(f'        <text x="{sx-4:.1f}" y="{sy-4:.1f}" text-anchor="end" class="lc-place">{sn}</text>')
    o.append(f'        <circle cx="{ex:.1f}" cy="{ey:.1f}" r="4" class="lc-marker--active"/>')
    o.append(f'        <text x="{ex+6:.1f}" y="{ey+3:.1f}" class="lc-place lc-place--active">{en}</text>')
    for (ll,txt,anch) in cfg['landmarks']:
        lx,ly=proj(*ll); dx=-3 if anch=='end' else 3
        o.append(f'        <text x="{lx+dx:.1f}" y="{ly:.1f}" text-anchor="{anch}" class="lc-landmark">{txt}</text>')
    for (wl,txt,anch) in cfg['waters']:
        wx,wy=proj(*wl); o.append(f'        <text x="{wx:.1f}" y="{wy:.1f}" text-anchor="{anch}" class="lc-water">{txt}</text>')
    return '\n'.join(o)

# Overview stops: (lon,lat, label, side) — side 'L' puts the label left, 'R' right.
OV_STOPS=[(HOMEPORT,'Home Port','L'),(MARINERSCOVE,'Mariner’s Cove','R'),
          (GULLHARBOR,'Gull Harbor','R')]
OV_WATERS=[(-70.80,42.33,'Open Water',7),(-70.64,42.40,'Harbor Mouth',5)]
# faint decorative depth contours, hand-placed across open water in the overview frame
OV_DEPTH=['M 60,52 Q 110,56 150,70 Q 195,82 224,104','M 58,92 Q 115,94 158,106 Q 198,116 220,138',
          'M 72,132 Q 120,130 162,142 Q 192,150 208,160']

def gen_overview(polys):
    """Regenerate the whole overview: symbol coast (+depth contours), and the full inner SVG
    for the home (.voyage-overview, dashed) and recap (.voyage-complete, solid)."""
    P,sc=overview_projector()
    cpaths=coast(polys,OVERVIEW['bbox'],OVERVIEW['tol'],OVERVIEW['minlen'],P,'        ')
    coast_g=('      <g fill="none" stroke="#0B2540" stroke-width="0.5"\n'
             '         stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke">\n'
             +'\n'.join(cpaths)+'\n      </g>')
    depth=('      <!-- Hand-drawn depth contours across the water (overview frame) -->\n'
           +'\n'.join('      <path d="'+d+'" class="lc-depth"/>' for d in OV_DEPTH))
    open('/tmp/overview-symbol.svg','w').write(coast_g+'\n'+depth)

    legnums=sorted(c['legnum'] for c in CFG.values())
    routes=[route_d(P,c['route']) for n in legnums for c in CFG.values() if c['legnum']==n]
    waters='\n'.join(f'            <text x="{P(lo,la)[0]:.1f}" y="{P(lo,la)[1]:.1f}" class="lc-water" '
                     f'style="font-size:{fs}px;">{txt}</text>' for lo,la,txt,fs in OV_WATERS)
    nm10=sc*(10/60.0); sbx=272-nm10
    scaleg=(f'            <g transform="translate({sbx:.1f},170)">\n'
            f'              <line x1="0" y1="0" x2="{nm10:.1f}" y2="0" stroke="#0B2540" stroke-width="0.5"/>\n'
            f'              <line x1="0" y1="-2" x2="0" y2="2" stroke="#0B2540" stroke-width="0.5"/>\n'
            f'              <line x1="{nm10:.1f}" y1="-2" x2="{nm10:.1f}" y2="2" stroke="#0B2540" stroke-width="0.5"/>\n'
            f'              <text x="{nm10/2:.1f}" y="-3" class="lc-caption" style="font-size:5.5px;">10 nm</text>\n'
            f'            </g>')
    compass='            <use href="#lc-compass" x="14" y="13" width="20" height="23"/>'
    def markers(mcls):
        o=[]
        for (ll,name,side) in OV_STOPS:
            x,y=P(*ll); dx=-4 if side=='L' else 4; ta='end' if side=='L' else 'start'
            o.append(f'            <circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" class="{mcls}"/>')
            o.append(f'            <text x="{x+dx:.1f}" y="{y+1.0:.1f}" text-anchor="{ta}" class="lc-place">{name}</text>')
        return '\n'.join(o)
    def consumer(tid,ttext,rcls,mcls,cap):
        return (f'          <svg viewBox="0 0 280 180" role="img" aria-labelledby="{tid}">\n'
                f'            <title id="{tid}">{ttext}</title>\n'
                f'            <rect width="280" height="180" fill="#F5EFE0"/>\n'
                f'            <rect width="280" height="180" fill="url(#lc-grain)"/>\n'
                f'            <use href="#lc-bay-master"/>\n\n'
                f'{waters}\n\n'
                f'            <!-- Leg paths — verified on real water. -->\n'
                +'\n'.join(f'            <path d="{d}" class="{rcls}"/>' for d in routes)+'\n\n'
                f'            <!-- Stops + labels. -->\n{markers(mcls)}\n\n'
                f'{compass}\n\n{scaleg}\n\n'
                f'            <text x="{sbx-6:.1f}" y="172" text-anchor="end" class="lc-caption">{cap}</text>\n'
                f'          </svg>\n')
    open('/tmp/overview-home.svg','w').write(consumer('voyage-overview-title',
        'The voyage: a multi-day sail. Replace this caption and the title with your trip’s own summary.',
        'lc-path--overview','lc-marker--overview','Sample voyage'))
    open('/tmp/overview-recap.svg','w').write(consumer('voyage-complete-title',
        'The completed voyage. Replace this caption and the title with your trip’s own summary.',
        'lc-path--complete','lc-marker--recap','Sample voyage · complete'))
    print(f'overview: {len(cpaths)} coast paths, {sc:.0f}px/deg -> /tmp/overview-{{symbol,home,recap}}.svg',file=sys.stderr)

def main(osm):
    polys=load_osm(osm)
    print(f'loaded {len(polys)} coastline polylines',file=sys.stderr)
    for fname,cfg in CFG.items():
        proj,sc=projector(cfg['bbox'])
        cpaths=coast(polys,cfg['bbox'],cfg['tol'],cfg['minlen'],proj,'  ')
        # reference SVG (standalone, coastline only) committed to docs/cartography/
        ref=(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 180">\n'
             f'<!-- {fname}: OSM coastline, bbox(W,S,E,N)={cfg["bbox"]}, '
             f'DP tol={cfg["tol"]}deg, min-len={cfg["minlen"]}deg, projected into the 280x180 chart. '
             f'Regenerate with gen-osm-legs.py. -->\n'
             f'<rect width="280" height="180" fill="#F5EFE0"/>\n'
             f'<g stroke="#0B2540" stroke-width="0.5" fill="none" stroke-linecap="round" stroke-linejoin="round">\n'
             +'\n'.join(cpaths)+f'\n</g>\n</svg>\n')
        open(fname+'.svg','w').write(ref)
        npts=sum(p.count(',') for p in cpaths)
        print(f'{fname}: {len(cpaths)} paths, ~{npts} pts -> {fname}.svg',file=sys.stderr)
        # inline + modal snippets for pasting into index.html (written to /tmp)
        ind16='                '; cg16='\n'.join(coast(polys,cfg['bbox'],cfg['tol'],cfg['minlen'],proj,'                  '))
        n=cfg['legnum']
        inpage=(f'              <svg viewBox="0 0 280 180" role="img" aria-labelledby="leg-{n}-title">\n'
                f'                <title id="leg-{n}-title">{cfg["title"]}</title>\n'
                f'                <rect width="280" height="180" fill="#F5EFE0"/>\n'
                f'                <rect width="280" height="180" fill="url(#lc-grain)"/>\n\n'
                f'                <!-- Faithful OSM-traced coastline (see docs/cartography/{fname}.svg) -->\n'
                f'                <g class="lc-coastline" stroke="#0B2540" stroke-width="0.5" fill="none"\n'
                f'                   stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke">\n'
                f'{cg16}\n                </g>\n\n'
                f'{bridge_g(cfg,proj,ind16)}'
                f'                <path d="{route_d(proj,cfg["route"])}" class="lc-path"/>\n\n'
                f'{labels(cfg,proj)}\n\n'
                f'                <use href="#lc-compass" x="14" y="14" width="22" height="25"/>\n'
                f'{scalebar(sc)}\n              </svg>\n')
        open(f'/tmp/{fname}.inpage.svg','w').write(inpage)
        # modal snippet: same coast + route, but numbered callout markers (1..4) instead
        # of place labels. Drops into the <template id="leg-modal-day-N"> .leg-modal-chart svg.
        cg10='\n'.join(coast(polys,cfg['bbox'],cfg['tol'],cfg['minlen'],proj,'          '))
        mk=[]
        for i,w in enumerate(cfg['markers']):
            mx,my=proj(*w)
            mk.append(f'          <g class="leg-marker" transform="translate({mx:.1f}, {my:.1f})"><circle r="6"/><text y="0">{i+1}</text></g>')
        modal=(f'      <svg viewBox="0 0 280 180" role="img" aria-label="Day {n} sail leg with numbered editorial callouts">\n'
               f'        <rect width="280" height="180" fill="#F5EFE0"/>\n'
               f'        <rect width="280" height="180" fill="url(#lc-grain)"/>\n\n'
               f'        <!-- Faithful OSM-traced coastline (see docs/cartography/{fname}.svg) -->\n'
               f'        <g class="lc-coastline" stroke="#0B2540" stroke-width="0.5" fill="none"\n'
               f'           stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke">\n'
               f'{cg10}\n        </g>\n\n'
               f'        <!-- Leg path (reused from in-page chart) -->\n'
               f'        <path d="{route_d(proj,cfg["route"])}" class="lc-path" style="stroke-dashoffset: 0;"/>\n\n'
               f'        <!-- Numbered markers at the callout coordinates -->\n'
               f'        <g class="leg-markers">\n'+'\n'.join(mk)+f'\n        </g>\n      </svg>\n')
        open(f'/tmp/{fname}.modal.svg','w').write(modal)
    # Homepage overview + recap: regenerate the WHOLE overview (coast + routes + markers
    # + furniture). Paste /tmp/overview-symbol.svg -> #lc-bay-master,
    # overview-home.svg -> .voyage-overview svg, overview-recap.svg -> .voyage-complete svg.
    gen_overview(polys)
    print('done',file=sys.stderr)

if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)>1 else 'coast.osm')
