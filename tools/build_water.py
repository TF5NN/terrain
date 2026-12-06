#!/usr/bin/env python3
"""Builds the water map in v1/water/ from IS 50V (Náttúrufræðistofnun, CC BY 4.0).

Requires:  pip install numpy
Run:       python3 tools/build_water.py /path/to/a/folder     # about two minutes

The folder is where the two IS 50V layers are kept, as GeoJSON in WGS 84; they are fetched
from Náttúrufræðistofnun's map service if they are not there yet (about 130 MB):

  strandlina.json   IS_50V:strandlina_flakar   land: the mainland and islands (107), skerries (606)
  vatnafar.json     IS_50V:vatnafar_flakar     lakes (701 with yfirbordsvatn 3), rivers (701 with
                                               yfirbordsvatn 1), islands in them (606); glaciers
                                               (yfirbordsvatn 4) are left out: they are land here

Every cell gets one of four values, taken at the cell's centre:

  0 land   1 sea   2 lake   3 river

What it writes (on the ArcticDEM map grid, EPSG:3413, row 0 = south, as the height layers):

  v1/water/near/<row>_<col>.bin.gz   40 m cells, 100 x 100 a tile (4 km), as the near layer
  v1/water/fine/<row>_<col>.bin.gz   100 m cells, 100 x 100 a tile (10 km), as the fine layer
  v1/water/medium.bin.gz             250 m cells for the whole region
  v1/water/<layer>-tiles.bin.gz      one byte a tile: its value where the whole tile is one
                                     kind, 255 where the tile is stored
  v1/manifest.json                   gains a "water" entry; the rest is kept as it is

Tiles are 8-bit, row-wise differences (wrapping), gzipped, as the height layers. horizon.js
reads the water layer that matches the height layer it reads at each distance.
"""
import gzip, json, math, os, sys, urllib.parse, urllib.request
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'v1')
WFS = 'https://gis.natt.is/geoserver/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=application/json&'
SOURCES = {
    'strandlina.json': dict(typeNames='IS_50V:strandlina_flakar', propertyName='fitjuflokkur,gagnasafn,geom'),
    'vatnafar.json': dict(typeNames='IS_50V:vatnafar_flakar', propertyName='fitjuflokkur,yfirbordsvatn,geom', CQL_FILTER='yfirbordsvatn<>4'),
}
LAND, SEA, LAKE, RIVER, STORED = 0, 1, 2, 3, 255
LAYERS = {'near': dict(cell=40, tile=100), 'fine': dict(cell=100, tile=100), 'medium': dict(cell=250)}

# ---- ArcticDEM's grid, EPSG:3413: the same formulas as toGrid() in horizon.js ----
A = 6378137.0; F = 1 / 298.257223563; E2 = 2 * F - F * F; E = math.sqrt(E2)
TRUE_SCALE_LAT = math.radians(70); CENTRAL_MERIDIAN = -45


def t_factor(phi):
    s = np.sin(phi)
    return np.tan(np.pi / 4 - phi / 2) / ((1 - E * s) / (1 + E * s)) ** (E / 2)


M_C = math.cos(TRUE_SCALE_LAT) / math.sqrt(1 - E2 * math.sin(TRUE_SCALE_LAT) ** 2)
T_C = float(t_factor(TRUE_SCALE_LAT))


def to_grid(lon, lat):
    rho = A * M_C * t_factor(np.radians(lat)) / T_C
    lam = np.radians(lon - CENTRAL_MERIDIAN)
    return rho * np.sin(lam), -rho * np.cos(lam)


def fetch(folder):
    for name, query in SOURCES.items():
        path = os.path.join(folder, name)
        if os.path.exists(path): continue
        print(f'fetching {name} from Náttúrufræðistofnun', flush=True)
        with urllib.request.urlopen(WFS + urllib.parse.urlencode(query), timeout=900) as r, open(path + '.part', 'wb') as fh:
            fh.write(r.read())
        os.replace(path + '.part', path)


def polygons(path, keep):
    """(value, [rings]) for each polygon in a GeoJSON file; keep(properties) gives its value or None."""
    for f in json.load(open(path, encoding='utf-8'))['features']:
        value = keep(f['properties'])
        g = f['geometry']
        if value is None or not g: continue
        for p in (g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]):
            yield value, [np.asarray(r, dtype=np.float64) for r in p]


def rasterise(manifest, cell, groups):
    """The water map at `cell` metres: a uint8 array, row 0 = south.

    groups: (value, [polygons]) in drawing order, each polygon a list of rings (lon, lat). A cell
    takes a group's value where its centre is inside the group's polygons by the even-odd rule:
    an odd number of edges to its left. Holes (islands in lakes, lakes in islands) need nothing
    more, as long as a group's polygons do not overlap one another.
    """
    x0, y0 = manifest['x0'], manifest['y0']
    cols, rows = manifest['widthMetres'] // cell, manifest['heightMetres'] // cell
    grid = np.full((rows, cols), SEA, dtype=np.uint8)
    for value, polys in groups:
        flip = np.zeros((rows, cols + 1), dtype=np.uint8)
        for rings in polys:
            for ring in rings:
                gx, gy = to_grid(ring[:, 0], ring[:, 1])
                px, py = (gx - x0) / cell, (gy - y0) / cell  # cell c spans [c, c + 1); its centre is c + 0.5
                ax, ay, bx, by = px, py, np.roll(px, -1), np.roll(py, -1)
                lo, hi = np.minimum(ay, by), np.maximum(ay, by)
                r0 = np.clip(np.ceil(lo - 0.5), 0, rows).astype(np.int64)   # rows whose centre is in [lo, hi)
                r1 = np.clip(np.ceil(hi - 0.5), 0, rows).astype(np.int64)
                n = np.maximum(r1 - r0, 0)
                if not n.any(): continue
                e = np.repeat(np.arange(len(n)), n)
                r = r0[e] + (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n))
                yc = r + 0.5
                xc = ax[e] + (yc - ay[e]) * (bx[e] - ax[e]) / (by[e] - ay[e])
                c = np.clip(np.ceil(xc - 0.5), 0, cols).astype(np.int64)    # first cell whose centre is right of the edge
                np.bitwise_xor.at(flip, (r, c), 1)
        inside = (np.cumsum(flip[:, :cols], axis=1, dtype=np.uint8) & 1).astype(bool)
        grid[inside] = value
        print(f'  {cell} m: {["land", "sea", "lake", "river"][value]} {int(inside.sum())} cells', flush=True)
    return grid


def pack(values):
    """Row-wise differences (wrapping), gzip: as the height layers."""
    q = values.astype(np.uint8); d = q.copy(); d[:, 1:] = q[:, 1:] - q[:, :-1]
    return gzip.compress(d.tobytes(), compresslevel=9, mtime=0)


def main(folder):
    os.makedirs(folder, exist_ok=True); fetch(folder)
    manifest = json.load(open(os.path.join(OUT, 'manifest.json'), encoding='utf-8'))
    land = [r for _, r in polygons(os.path.join(folder, 'strandlina.json'), lambda p: LAND)]
    water = list(polygons(os.path.join(folder, 'vatnafar.json'),
                          lambda p: LAND if p['fitjuflokkur'] == 606 else {1: RIVER, 3: LAKE}.get(p['yfirbordsvatn'])))
    # Land on the sea, then rivers, then lakes over them, then the islands in lakes and rivers.
    shapes = [(LAND, land), (RIVER, [r for v, r in water if v == RIVER]), (LAKE, [r for v, r in water if v == LAKE]),
              (LAND, [r for v, r in water if v == LAND])]
    out = os.path.join(OUT, 'water'); entry = {}
    os.makedirs(out, exist_ok=True)
    for name, L in LAYERS.items():
        grid = rasterise(manifest, L['cell'], shapes)
        counts = {k: int((grid == v).sum()) for k, v in (('land', LAND), ('sea', SEA), ('lake', LAKE), ('river', RIVER))}
        if name == 'medium':
            data = pack(grid)
            with open(os.path.join(out, 'medium.bin.gz'), 'wb') as fh: fh.write(data)
            entry[name] = dict(cellMetres=L['cell'], cols=grid.shape[1], rows=grid.shape[0], file='water/medium.bin.gz', totalBytes=len(data))
            print(name, counts, f'{len(data) / 1e3:.0f} KB', flush=True)
            continue
        per = L['tile']; tr, tc = grid.shape[0] // per, grid.shape[1] // per
        index = np.zeros((tr, tc), dtype=np.uint8); total = 0
        os.makedirs(os.path.join(out, name), exist_ok=True)
        for f in os.listdir(os.path.join(out, name)): os.remove(os.path.join(out, name, f))
        for ty in range(tr):
            for tx in range(tc):
                t = grid[ty * per:(ty + 1) * per, tx * per:(tx + 1) * per]
                if (t == t[0, 0]).all(): index[ty, tx] = t[0, 0]; continue
                index[ty, tx] = STORED; data = pack(t); total += len(data)
                with open(os.path.join(out, name, f'{ty}_{tx}.bin.gz'), 'wb') as fh: fh.write(data)
        tiles = gzip.compress(index.tobytes(), compresslevel=9, mtime=0)
        with open(os.path.join(out, f'{name}-tiles.bin.gz'), 'wb') as fh: fh.write(tiles)
        stored = int((index == STORED).sum())
        entry[name] = dict(cellMetres=L['cell'], cellsPerTile=per, tileCols=tc, tileRows=tr, tiles=f'water/{name}-tiles.bin.gz',
                           tileCount=stored, totalBytes=total)
        print(name, counts, f'{stored} tiles, {total / 1e6:.2f} MB', flush=True)
    manifest['water'] = dict(
        values={'0': 'land', '1': 'sea', '2': 'lake', '3': 'river'}, taken='at the centre of each cell',
        source='IS 50V strandlína and vatnafar (glaciers left out), Náttúrufræðistofnun, CC BY 4.0',
        version=json.load(open(os.path.join(folder, 'strandlina.json'), encoding='utf-8'))['features'][0]['properties'].get('gagnasafn'),
        layers=entry)
    with open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8') as fh: json.dump(manifest, fh, indent=1, ensure_ascii=False)


if __name__ == '__main__':
    main(sys.argv[1])
