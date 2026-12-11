#!/usr/bin/env python3
"""Cut the map's piece out of the Copernicus GLO-30 elevation model into assets/source/dem/.

    pip install tifffile imagecodecs   # only for this script: the tile is a deflate-compressed COG
    python3 assets/scripts/crop_dem.py

Downloads the 1° tile N37E025 (about 4.7 MB) into assets/source/dem/.cache/ (not committed) and
writes copernicus-glo30.png (heights in the Terrarium RGB encoding, so the converter needs no
GeoTIFF reader) and copernicus-glo30.json (where its pixels are). The crop is a few kB.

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


if __name__ == "__main__":
    main()
