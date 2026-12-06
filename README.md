# Terrain layers for Iceland

Small terrain files for the whole of Iceland and one calculation on top of
them: the **horizon** around a point, meaning how many degrees the ground
rises above the level line in every compass direction.

It is shared by [Northbound](https://github.com/TF5NN/sat-track) (will a
satellite pass clear the mountains?) and
[Sightline](https://github.com/TF5NN/sightline). It is published as plain
files at `https://tf5nn.github.io/terrain/`; there is no server.

## Using it

```js
import { openTerrain, angleAt } from 'https://tf5nn.github.io/terrain/v1/horizon.js';

const terrain = await openTerrain('https://tf5nn.github.io/terrain/v1/');
if (await terrain.covers(64.1293, -21.919)) {
  const horizon = await terrain.horizon({ lat: 64.1293, lon: -21.919 });
  angleAt(horizon, 35);        // degrees the ground rises on a bearing of 35°
  horizon.groundMetres;        // ground height above sea level at the point
}
```

- `horizon.angles[i]` is the angle on true bearing `i × horizon.stepDegrees`
  (every half degree by default).
- `antennaMetres` (default 2) is the height of the eye or antenna above ground.
- `closeDetail: true` reads the ground under the viewer and the closest 500 m
  from the 10 m data (the `detail` layer, below) instead of the 40 m layer,
  and counts the ground from 10 m out instead of 100 m. On a hilltop or a
  slope that is the difference between a horizon that is roughly right and
  one that misses the hillside beside you (see "How good it is"). About twice
  the download. Northbound asks for it. Off unless asked for;
  `horizon.closeDetail` and `horizon.nearestMetres` say what was done.
- `covers()` is true on land in Iceland and false everywhere else.
- `waterAt(lat, lon)` says what is at a point from the water map (below):
  `'land'`, `'sea'`, `'lake'`, `'river'` or `'glacier'`.
- It runs in browsers and in Node 20 or newer. Tiles are remembered, so a
  second horizon nearby is quick.

One horizon fetches about 25–55 KB in 8–18 small requests and takes well
under a second; with `closeDetail`, about 60–110 KB.

### Can one antenna see another?

```js
const seen = await terrain.sight({
  from: { lat: 64.208, lon: -21.712, antennaMetres: 2 },
  to: { lat: 63.97639, lon: -21.635, antennaMetres: 10 },
});
seen.clearanceMetres;   // least height of the line above the ground; negative = ground above the line
seen.worstAtMetres;     // how far from `from` that is
seen.distanceMetres; seen.bearingDegrees; seen.angleDegrees;   // where the far antenna is
```

`terrain.profile({ from, to })` gives the ground along the same path instead:
`distances` (metres from `from`) and `ground` (metres above sea level, without
the Earth's curve), first and last being the two ends. One path on its own
fetches about 10–85 KB depending on its length (the longest was 256 km); the
same eight sites from one point came to about 180 KB.
Sightline runs its radio link estimate on it for a first look at each station.
Compared with the same estimate on the 10 m data, over 343 paths at 145 MHz:
the margin differed by 0.6 dB in the middle case, 90% of paths were within
−4 to +1 dB, and 338 landed in the same band (good, marginal, unlikely), the
other five in the band next to it.

`sight()` gives `null` when either end is outside the layers. It reads the
40 m layer within 2 km of either end and the 100 m layer elsewhere; the middle
of a long path is tried on the 1 km layer first and read finer only when that
comes near the line. Ground within 100 m of either end is left out. One line
on its own fetches about 10–35 KB; lines from the same spot share tiles, so
eight hilltop sites around Iceland from one point came to about 105 KB.

Read the answer in three bands: 0 m or more is clear; down to −40 m is
marginal (the line may in truth just clear); below that is blocked. Against
the 10 m data, over 343 lines from 43 look-outs to eight hilltop sites: no
blocked line was called clear, no clear line was called blocked, 310 of the
330 blocked lines were called blocked outright and 10 of the 13 clear lines
clear; the rest fell in the marginal band. It is plain geometry: no Fresnel
zone and no bending over ridges, which Sightline's full profile works out.

### The 10 m data itself

```js
const g = toGrid(64.208, -21.712);                 // EPSG:3413 metres
const heights = await terrain.detail([g.x], [g.y]); // metres above mean sea level
```

`terrain.detail(xs, ys)` reads the fourth layer, `detail`, which is different in
kind from the other three: it is not "highest ground per cell" but a copy of
ArcticDEM's 10 m mosaic, cell for cell on the same grid, to the nearest metre.
It is of no use for a safe horizon. It is for a terrain profile that should
match one read from ArcticDEM, and Sightline uses it for the first draft of a
profile in Iceland.

- Each height is blended from the four cells around the point, as Sightline
  blends ArcticDEM's own files.
- Sea reads 0. A hole in ArcticDEM (it has no data over much of the open sea)
  reads `NaN`, never 0; so does anywhere outside the layers.
- It is cut into 2 km tiles of about 9 KB. A path costs roughly 8–10 KB a
  kilometre, against about 110 KB a kilometre from ArcticDEM's own files: on
  five real paths of 6 to 99 km, 0.1–0.8 MB instead of 1.1–10.3 MB, and
  Sightline's final link margin was the same to 0.01 dB.
- `npm test` compares 600 points in four squares with the mosaics: none differs
  by more than 0.8 m, and the layer is not biased high or low.
- `terrain.hasDetail` says whether the layers have it.

## Drawing the view

**Experimental:** the settings and functions below may still change until the
apps use them. Try them on the [lab page](https://tf5nn.github.io/terrain/lab.html).

`v1/view.js` draws the terrain as seen from a point onto a `<canvas>`: as one
flat cut-out (as Northbound and Sightline draw it today), as a few cut-outs by
distance, or as ground shaded by distance, with lines along the skyline and the
ridges in front of it if wanted. The app draws everything else (the sky, a
satellite's pass, the sun and moon, stations, labels) on top, in the same
projection.

```js
import { openTerrainInBackground } from 'https://tf5nn.github.io/terrain/v1/background.js';
import { createView, buildScene, settingsFor, horizonOptions } from 'https://tf5nn.github.io/terrain/v1/view.js';

const terrain = await openTerrainInBackground('https://tf5nn.github.io/terrain/v1/');
const settings = settingsFor('standard', { palette: 'dark' });
const horizon = await terrain.horizon({ lat, lon, ...horizonOptions(settings) });
const view = createView(canvas, { settings, camera: { yaw: 120, pitch: 10, fieldDegrees: 110 }, onDraw: drawMarks });
view.setScene(buildScene(horizon, settings));

view.setCamera({ yaw: 140 });          // when the visitor drags; drawn at the next frame
view.project(az, el);                  // where a direction is on the canvas, in CSS pixels, or null
view.behind(az, el);                   // whether the drawn skyline hides it
```

The work is in three parts, so that turning the view never stutters:

| Part | What | When | Cost |
|---|---|---|---|
| 1. Calculation | `terrain.horizon()`: tiles and rays | a new spot, or a change to `rayStep`, `farDetail`, `closeDetail`, `antennaMetres` | 60–270 KB and 0.2–0.8 s on a desktop, in a worker |
| 2. Scene | `buildScene()`: the shapes, in degrees | a change to how it looks | 20–75 ms |
| 3. Frame | the camera turns | every frame while dragging | about 1 ms: the shapes are already on the graphics card |

- `openTerrainInBackground` is `openTerrain` in a web worker: the same
  functions, but a slow calculation never holds the page up. Where a worker
  cannot be started it quietly runs on the page (`terrain.background` says
  which).
- With WebGL a frame costs about the same at every setting: the scene is handed
  to the graphics card once and each frame only sends the camera. Without
  WebGL, `view.js` draws on a 2D canvas as the apps do today, with at most four
  shades of ground. `view.info.renderer` says which.
- `tools/check_view.cjs` draws 60 directions of view both ways in a real
  browser and compares them pixel by pixel.

**Settings** (`SETTINGS` in `view.js` lists them all, with what each redoes):
`style` (`cardboard`, `layers`, `shaded`), `layers` (where one cut-out ends and
the next begins, default 2 km and 15 km), `shades` (steps of distance for
`shaded`), `hazeKm` (how quickly the shading fades), `sea` and `ice` (water
and glaciers in their own colours, below), `skyline` and `ridges` (lines, on or off, and their widths; `ridgeFade` lets far
ridges fade into the haze),
`rayStep`, `farDetail`, `closeDetail`, `antennaMetres`, `palette` (`light`,
`dark` or your own colours) and `pixelRatio` (canvas pixels per CSS pixel;
by default the screen's, at most 2). The field of view is part of the camera,
so an app can set it from the screen's size and the way the phone is held, and
change it to zoom.

**Presets**, settled with the lab page on a phone (more testing may still move them):

| Preset | Look | Calculation |
|---|---|---|
| `quick` | one cut-out, no line: what the apps drew before | rays every 0.5°, `farDetail: 'standard'` |
| `standard` (the default) | ground shaded by distance in 32 steps, skyline and ridge lines | rays every 0.5°, `farDetail: 'smooth'` |
| `detailed` | the same in 63 steps | rays every 0.25°, `farDetail: 'fine'` |

The `layers` style (a few flat cut-outs by distance) stays available as a
setting. In the shaded style, `hazeKm` (default 5) is the distance at which
ground is halfway from the near colour to the far one: a quarter of the way at
a third of that distance, three quarters at three times it. So near hills
stay dark and only far mountains go pale.

`sea: true` (off by default; Sightline turns it on) draws water in the
palette's `sea` colour, fading into the haze like the land, in the `layers`
and `shaded` styles. Water is sea, fjords, lakes and rivers, from the water map
below; a headland or an island then stands out against it, where in the haze
alone it would melt into the land behind. `ice: true` does the same for
glaciers in the palette's `ice` colour (near white; a muted grey in `dark`),
which fades only half as much, as a glacier stays bright far off. Each ray says
how much of each step of distance is water and ice, evened out with the rays
beside it, so a shore or a glacier's edge is soft rather than sharp. The 2D
fallback draws neither yet.

On a mid-range Android phone the `standard` preset drew a frame in about
0.6 ms, and the lab's spin test (one full turn in four seconds) ran at the
screen's 60 frames a second, mostly with no late frame and at times one.

All three ask for `closeDetail`.

### farDetail: finer far ground for drawing

From 2 km out the horizon reads the 100 m layer, whose heights come in 20 m
steps, and from 15 km the 1 km layer. That is ample for the angle of a
mountain, but drawn large the far skyline is a staircase. `farDetail` reads it
more finely:

| `farDetail` | Reads | Download | 95% of directions within, against the 10 m data |
|---|---|---|---|
| `standard` (the default) | as above | 44 KB | 1.69° |
| `smooth` | the same, blended between cells | 44 KB | 1.61° |
| `fine` | 40 m layer to 5 km, 100 m to 40 km, all blended | 149 KB | 1.53° |
| `finest` | 40 m layer to 15 km, 100 m beyond, all blended | 584 KB in about 240 requests | 1.51° |

Averages over the seven spots under "How good it is", without `closeDetail`;
with it the downloads are about 40 KB more. Blending follows the ground between
the cells' highest points, so the finer choices read a few hundredths of a
degree lower on average than `standard`, which stays the safe choice for
"will I see it?".

**The skyline the app tests a pass against should be the one it draws.** With
`view.behind()`, or with `angleAt()` on the same horizon, it is. An app that
draws with `farDetail: 'fine'` but decides "clear" or "blocked" from a
`standard` horizon may show a satellite behind a ridge it calls clear, or the
other way round, by a few tenths of a degree.

### depth: what the ground in front of the skyline is made of

`horizon({ ..., depth: true })` also gives `depth.edges`: for 64 distances from
10 m to 100 km (`DEPTH_DISTANCES`, each about 16% further than the last), the
highest ground nearer than that distance on every bearing.
`edges[k * angles.length + i]` is in degrees, −90 where there is none; the
last of them is the skyline itself. Everything `view.js` draws comes from it.
It costs no download and no noticeable time, and is about 180 KB of numbers
at 0.5° rays.

With it come `depth.sea` and `depth.ice` (one byte for each of the same steps
and rays): how much of the ground that comes into view in that step is water,
and how much is glacier, 0 to 255, by the degrees it fills. Water comes from the water map, which the horizon then
reads alongside the heights: about twice the requests (roughly 40) and
150 KB more, the same time. Layers without a water map fall back to ground
at sea level, which finds open sea but not fjords (ArcticDEM reads their water
as a few metres), lakes or glaciers.

### The water map

Sea, lakes, rivers and glaciers from IS 50V, the national 1:50 000 map
(Náttúrufræðistofnun, which took over from Landmælingar Íslands), on the same
grid as the height layers: 40 m cells where `near` is used, 100 m where `fine`
is, 250 m beyond. Each cell holds what is at its centre: land, sea, lake or
river or glacier (nunataks and moraines IS 50V leaves out of a glacier are
land; a lake at a glacier's edge is water). IS 50V's water and ice are drawn
from satellite images to about 10 m. About 1.5 MB in all; a horizon reads
100–250 KB of it.

## The idea

Each cell of a layer holds the **highest ground inside it**, like the maximum
elevation figures on an aeronautical chart. Coarse cells are enough far away,
because the angle to a mountain barely depends on fine detail at a distance;
fine cells are only needed close in.

| Layer | Cell | Height step | Used for | Files | Size |
|---|---|---|---|---|---|
| `near` | 40 m | 2 m | 100 m to 2 km | 7,391 tiles of 4 km | 29 MB |
| `fine` | 100 m | 20 m | 2 km to 15 km | 1,279 tiles of 10 km | 2.2 MB |
| `medium` | 1 km | 1 m | 15 km to 100 km | one file | 155 KB |
| `detail` | 10 m | 1 m | profiles (not the horizon) | 30,424 tiles of 2 km | 272 MB |

Because cells hold their highest ground and heights are rounded up, the
horizon reads slightly high. That is deliberate: it is the safe side for
"will I see it?".

Height steps matter in opposite ways near and far. Twenty metres of rounding
is nothing on a ridge 5 km away, but on ground 40 m away it would be a 27°
mistake, so the near layer keeps 2 m steps.

## How good it is

`npm test` compares the calculation with horizons computed straight from the
10 m ArcticDEM data, counting terrain from 100 m outward:

| Spot | Average difference | 95% of directions within |
|---|---|---|
| Reykjavík, Öskjuhlíð hill | +0.12° | 0.37° |
| Foot of Esja, Kollafjörður | +0.32° | 0.99° |
| Þingvellir | +0.20° | 0.45° |
| Esja, top plateau | −0.58° | 1.55° |
| Úlfarsfell hilltop | +0.29° | 1.22° |
| Esja, steep south slope | −1.27° | 3.62° |
| Vífilsfell, steep slope | −0.14° | 3.64° |

Within 2 km the 40 m cells are blended with their neighbours, not taken whole:
a single cell 100 m away fills some 20° of the view, and taken whole it draws
the skyline in flat steps.

**That comparison flatters steep ground**, because its reference leaves out the
nearest 100 m just as the horizon does. On a slope, the hillside beside you is
the horizon. Against the true skyline, taken from ArcticDEM's 2 m data from
4 m out (`tools/make_close_reference.py`), 95% of directions are within:

| Spot | Without `closeDetail` | With it | Read more than 2° too low, without / with |
|---|---|---|---|
| Reykjavík, Öskjuhlíð hill | 0.4° | 0.4° | none / none |
| Foot of Esja, Kollafjörður | 1.0° | 1.0° | none / none |
| Þingvellir | 0.5° | 0.4° | none / none |
| Esja, top plateau | 2.0° | 0.6° | 5% / none |
| Úlfarsfell hilltop | 12.9° | 2.2° | 28% / 6% |
| Esja, steep south slope | 29.7° | 1.1° | 47% / none |
| Vífilsfell, steep slope | 27.7° | 1.7° | 43% / none |

So without `closeDetail` the horizon is good on ordinary ground and badly low
on hilltops and slopes: it can call a direction clear when the ground beside
you blocks it. With it, the worst spot is within about two degrees.

How `closeDetail` was arrived at, each step measured at these spots:

- The 10 m data in place of the 40 m layer, still from 100 m out, helped a
  little (the steep spots in the first table went from 3.6° to 2.3–3.1°), and
  only in the closest 500 m: reading it out to 1 km or 2 km changed nothing.
  So it is used to 500 m and the 40 m layer keeps 500 m to 2 km.
- The viewer's own ground height has to come from the 10 m data too. Near
  terrain from the 10 m data seen from a viewer placed by the 40 m layer,
  which on a slope reads several metres high, came out worse than either.
- Counting the ground from closer in is what matters most. At the three worst
  spots, 95% of directions were within 12.9–27.0° with the nearest 100 m left
  out, 5.0–11.4° with 50 m, 1.7–4.2° with 25 m and 1.1–2.2° with 10 m.
- The 100 m limit was there because 40 m cells put up walls that are not
  there. With the 10 m data no direction at any spot read more than 2° too
  high, at any of those limits.
- Úlfarsfell keeps two degrees of error. The 2 m data has something 14° above
  eye level within 25 m of that point, probably the mast or a structure on
  the summit; the 10 m data smooths it away.

Seven spots, three of them steep, is enough to show the direction and not
enough to promise these figures everywhere. And with ground 10 m away
counting, the answer on a slope depends on the position being right to a few
metres.

On gentle ground it is within about a degree and errs high. On hilltops and
steep slopes, 40 m cells are coarse for the nearest few hundred metres, so the
error is a few degrees and can go either way.

Near the horizon a satellite climbs about a degree every 10–20 seconds, so on
gentle ground this is a few seconds of pass time. In a trial with 792 real
satellite passes at each of the first three spots, 95% of rise and set times
through terrain were within 6–13 seconds of the full-data answer. The worst
cases, up to about 100 seconds, are passes that skim along a ridge line, where
any small difference moves the time a lot.

What it does not know:

- **The nearest ground.** Without `closeDetail`, anything closer than 100 m:
  at that range 40 m cells say more about which cell you stand in than about
  the terrain, and put up walls that are not there, so it is left out, and on
  a hilltop or slope the horizon reads far too low (the table above). With
  `closeDetail`, anything closer than 10 m.
- The ground height at the spot is good to a couple of metres on gentle
  ground and reads up to about 10 m high on steep slopes; with `closeDetail`
  it is the 10 m data's own, good to a few metres there too.
- Buildings and trees are only partly in the data, and nothing built or grown
  since the survey is.
- Anywhere outside Iceland.

## File format (version 1)

Everything is in `v1/`. A change that would break readers goes in a new
folder, so `v1/` stays as it is.

- `manifest.json` describes the grid and the layers, and holds a bitmap of
  which tiles exist. Tiles that are all sea are not stored.
- The grid is ArcticDEM's own: EPSG:3413, metres, with the origin and size in
  the manifest. Row 0 is the southern edge.
- `near/<row>_<col>.bin.gz` and `fine/<row>_<col>.bin.gz` are 100 × 100 cells.
  `near` is 16-bit little-endian, `fine` is 8-bit. A value times the layer's
  height step is metres above mean sea level; 0 is sea or no data.
- Each row is stored as differences from the value to its left, wrapping,
  then gzipped. `horizon.js` undoes both.
- `water/` is the water map, described by `manifest.water`.
  `water/near/<row>_<col>.bin.gz` (40 m cells) and `water/fine/<row>_<col>.bin.gz`
  (100 m) are tiled as `near` and `fine`, 8-bit: 0 land, 1 sea, 2 lake,
  3 river, 4 glacier. `water/near-tiles.bin.gz` and `water/fine-tiles.bin.gz` hold one
  byte a tile: its value where the whole tile is one kind, 255 where the tile
  is stored. `water/medium.bin.gz` is the whole region at 250 m. Encoded as the
  height layers.

## Rebuilding the layers

Needed only if ArcticDEM publishes a new version, or IS 50V a new water map
(`build_water.py` on its own; it keeps the rest of the manifest).

```sh
pip install numpy rasterio pyproj
# fetch the 10 m mosaics for the squares listed in v1/manifest.json (about 2.9 GB) from
# https://pgc-opendata-dems.s3.us-west-2.amazonaws.com/arcticdem/mosaics/v4.1/10m/<square>/<square>_10m_v4.1_dem.tif
python3 tools/build_layers.py /path/to/the/tifs       # about three minutes
python3 tools/build_detail.py /path/to/the/tifs       # the 10 m detail layer; about half an hour
python3 tools/make_reference.py /path/to/the/tifs     # reference horizons for the tests
python3 tools/make_detail_reference.py /path/to/the/tifs   # reference heights for the detail layer's test
python3 tools/make_close_reference.py /path/to/the/tifs    # true horizons from the 2 m data (needs a connection)
python3 tools/make_sight_reference.py /path/to/the/tifs   # reference lines of sight for the tests
python3 tools/build_water.py /path/to/a/folder        # the water map: fetches IS 50V (about 150 MB) if not there
npm test
node tools/check_view.cjs                            # the drawing, in a browser (needs playwright)
```

`tools/geoid.json` is the sea-level table from Sightline (EGM96, every half
degree), used to turn ArcticDEM's ellipsoid heights into heights above sea
level.

## Publishing

In the repository's **Settings → Pages**, choose **Deploy from a branch**,
branch `main`, folder `/ (root)`. The empty `.nojekyll` file tells GitHub to
serve the files as they are.

## Credits and licence

DEMs provided by the Polar Geospatial Center under NSF-OPP awards 1043681,
1559691, 1542736, 1810976, and 2129685.

Porter, Claire, et al., 2023, "ArcticDEM, Version 4.1",
https://doi.org/10.7910/DVN/3VDC4W, Harvard Dataverse, V1.

The water map is made from "IS 50V Strandlína" and "IS 50V Vatnafar" by
[Náttúrufræðistofnun](https://www.natt.is), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (release of
23 November 2026, turned into cells).

The code and this arrangement of the data are by Gunnar B. Guðlaugsson
(TF5NN), licensed CC BY 4.0; see [`LICENSE`](LICENSE). The underlying
elevation data keeps PGC's terms.
