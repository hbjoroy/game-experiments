#!/usr/bin/env python3
"""Cut the map's piece out of the Copernicus GLO-30 elevation model into assets/source/dem/.

    pip install tifffile imagecodecs   # only for this script: the tile is a deflate-compressed COG
    python3 assets/scripts/crop_dem.py

Downloads the 1° tile N37E025 (about 4.7 MB) into assets/source/dem/.cache/ (not committed) and
writes copernicus-glo30.png (heights in the Terrarium RGB encoding, so the converter needs no
GeoTIFF reader) and copernicus-glo30.json (where its pixels are). The crop is a few kB. It also writes backdrop.png and
backdrop.json: the land round the map out to about 6 km every 64 m on the game's local grid, with its
landmarks, for the client's distant backdrop (about 23 kB; build_models.sh copies both into the stream).

Copernicus GLO-30 is a 1 arc-second (about 25 × 31 m here) surface model from the TanDEM-X mission
(2011-2015), heights in metres above the EGM2008 geoid, the sea flattened to about 0. It replaced
the Terrain Tiles (SRTM 2000 and EU-DEM) on 2026-12-11: it is sharper at the shore and registers
better with the coastline (README, Decisions). Licence: the Copernicus WorldDEM-30 licence, which
allows reproduction, distribution and adaptation with this notice: produced using Copernicus
WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under
COPERNICUS by the European Union and ESA; all rights reserved. The organisations in charge of the
Copernicus programme by law or by delegation do not incur any liability for any use of the
Copernicus WorldDEM-30.
"""

from __future__ import annotations

import json
import math
import urllib.request
from pathlib import Path

import tifffile
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "source" / "dem"
CACHE = OUT / ".cache"
TILE = "Copernicus_DSM_COG_10_N37_00_E025_00_DEM"
URL = f"https://copernicus-dem-30m.s3.amazonaws.com/{TILE}/{TILE}.tif"
# The tile's grid: pixel (0, 0) is centred on 38°N 25°E (PixelIsPoint), one arc-second steps.
NORTH, WEST, STEP = 38.0, 25.0, 1 / 3600
BBOX = (25.1395, 37.0785, 25.1570, 37.0895)  # as in osm_to_world.py
MARGIN = 4  # pixels beyond the bbox, so bilinear sampling at the map edge has neighbours


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    tif = CACHE / f"{TILE}.tif"
    if not tif.exists():
        req = urllib.request.Request(URL, headers={"User-Agent": "map-tool/1.0"})
        tif.write_bytes(urllib.request.urlopen(req).read())
    dem = tifffile.imread(tif)
    c0 = math.floor((BBOX[0] - WEST) / STEP) - MARGIN
    c1 = math.ceil((BBOX[2] - WEST) / STEP) + MARGIN
    r0 = math.floor((NORTH - BBOX[3]) / STEP) - MARGIN
    r1 = math.ceil((NORTH - BBOX[1]) / STEP) + MARGIN
    crop = dem[r0 : r1 + 1, c0 : c1 + 1]
    # Terrarium: height + 32768 = R * 256 + G + B / 256.
    # Rounded to 1/256 m as one integer first, so a fraction that rounds up carries into G.
    pixels = [(q >> 16, (q >> 8) & 255, q & 255) for row in crop.tolist() for q in (round((h + 32768) * 256) for h in row)]
    img = Image.new("RGB", (crop.shape[1], crop.shape[0]))
    img.putdata(pixels)
    img.save(OUT / "copernicus-glo30.png", optimize=True)
    meta = {
        "source": URL,
        "encoding": "terrarium",
        "north": round(NORTH - r0 * STEP, 9),  # latitude of the centre of the first row
        "west": round(WEST + c0 * STEP, 9),  # longitude of the centre of the first column
        "step": STEP,
        "width": crop.shape[1],
        "height": crop.shape[0],
        "vertical": "EGM2008 geoid (about mean sea level)",
        "notice": "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved",
    }
    (OUT / "copernicus-glo30.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{OUT / 'copernicus-glo30.png'}: {crop.shape[1]}x{crop.shape[0]}, {crop.min():.1f}–{crop.max():.1f} m")
    backdrop(dem)


# The distant backdrop (web/src/render/backdrop.ts): the land around the map out to about 6 km,
# sampled every BACKDROP_CELL metres on the converter's local grid (x east, y north, metres from
# ORIGIN), so the client needs no projection. Heights rounded to whole metres (the PNG stays small).
ORIGIN = (37.0855, 25.1505)  # lat, lon — as in osm_to_world.py
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(ORIGIN[0]))
BACKDROP_CENTRE = (-200.0, -166.0)  # the map's middle
BACKDROP_HALF = 6400.0
BACKDROP_CELL = 64.0
# Landmarks the backdrop draws on the land: footprint centre and size (local metres) from OSM.
LANDMARKS = [
    {
        "id": "agioi-anargyroi",
        "kind": "Monastery",
        "name": "Μονή Αγίων Αναργύρων",
        "pos": [1248.5, -633.5],
        "size": [41.0, 29.0],
        "source": "OpenStreetMap way 449402219 (amenity=place_of_worship, name:el Μονή Αγίων Αναργύρων), 37.0798 N 25.1646 E",
        "confidence": "high: the only monastery mapped on the hillside south-east of the town, about 1.4 km from the seafront, where the owner's roof photos show a white monastery on the slope",
    },
]


def backdrop(dem) -> None:
    n = int(2 * BACKDROP_HALF / BACKDROP_CELL) + 1
    x0, y0 = BACKDROP_CENTRE[0] - BACKDROP_HALF, BACKDROP_CENTRE[1] - BACKDROP_HALF

    def height(x: float, y: float) -> float:
        lat, lon = ORIGIN[0] + y / M_PER_DEG_LAT, ORIGIN[1] + x / M_PER_DEG_LON
        fr, fc = (NORTH - lat) / STEP, (lon - WEST) / STEP
        r, c = math.floor(fr), math.floor(fc)
        tr, tc = fr - r, fc - c
        q = [[float(dem[r + i, c + j]) for j in (0, 1)] for i in (0, 1)]
        top = q[0][0] + (q[0][1] - q[0][0]) * tc
        bottom = q[1][0] + (q[1][1] - q[1][0]) * tc
        return max(0.0, top + (bottom - top) * tr)

    # row 0 is the southern edge (y0), like the converter's grids
    heights = [[round(height(x0 + i * BACKDROP_CELL, y0 + j * BACKDROP_CELL)) for i in range(n)] for j in range(n)]
    img = Image.new("RGB", (n, n))
    img.putdata([((h + 32768) >> 8, (h + 32768) & 255, 0) for row in heights for h in row])
    img.save(OUT / "backdrop.png", optimize=True)
    meta = {
        "source": URL,
        "encoding": "terrarium",
        "origin": [x0, y0],
        "cell": BACKDROP_CELL,
        "cols": n,
        "rows": n,
        "rows_from": "south",
        "landmarks": LANDMARKS,
        "notice": "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved",
    }
    (OUT / "backdrop.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    peak = max(max(row) for row in heights)
    print(f"{OUT / 'backdrop.png'}: {n}x{n} every {BACKDROP_CELL:g} m, up to {peak} m, {(OUT / 'backdrop.png').stat().st_size} bytes")


if __name__ == "__main__":
    main()
