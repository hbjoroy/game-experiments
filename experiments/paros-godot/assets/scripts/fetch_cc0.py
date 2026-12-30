#!/usr/bin/env python3
"""Download the CC0 originals listed in assets/source/cc0.json into assets/cache/ (standard library only).

    python3 -I assets/scripts/fetch_cc0.py [name ...]

`textures` entries get their colour, normal (OpenGL), roughness, AO and height maps; `models`
entries their glTF with its buffers and images; `hdris` entries the .hdr. Files already there are kept.
"""

import hashlib
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cache"
AGENT = {"User-Agent": "game-assets-fetch/1.0"}
MAPS = {"col": ("Diffuse", "diff", "col"), "nor": ("nor_gl",), "rough": ("Rough",), "ao": ("AO",), "disp": ("Displacement",)}


def get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as r:
        return r.read()


def save(url: str, path: Path, md5: str | None) -> str:
    if path.exists():
        return f"kept    {path.relative_to(CACHE)}"
    data = get(url)
    if md5 and hashlib.md5(data).hexdigest() != md5:
        raise SystemExit(f"{url}: checksum does not match")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return f"fetched {path.relative_to(CACHE)} ({len(data) // 1024} kB)"


def texture_jobs(name: str, item: dict, files: dict):
    for role, keys in MAPS.items():
        found = next((files[k] for k in keys if k in files), None)
        if not found:
            continue
        res = found.get(item["res"]) or found[sorted(found)[-1]]
        kind = "jpg" if "jpg" in res else "png"
        yield res[kind]["url"], CACHE / "textures" / name / f"{role}.{kind}", res[kind].get("md5")


def model_jobs(name: str, item: dict, files: dict):
    top = files["gltf"][item["res"]]["gltf"]
    base = CACHE / "models" / name
    yield top["url"], base / f"{name}.gltf", top.get("md5")
    for rel, f in top.get("include", {}).items():
        path = (base / rel).resolve()
        if base.resolve() not in path.parents:
            raise SystemExit(f"{name}: {rel} leaves its folder")
        yield f["url"], path, f.get("md5")


def hdri_jobs(name: str, item: dict, files: dict):
    f = files["hdri"][item["res"]]["hdr"]
    yield f["url"], CACHE / "hdris" / f"{name}.hdr", f.get("md5")


def main() -> None:
    wanted = set(sys.argv[1:])
    spec = json.loads((ROOT / "source" / "cc0.json").read_text())
    kinds = {"textures": texture_jobs, "models": model_jobs, "hdris": hdri_jobs}
    items = [(kind, name, item) for kind in kinds for name, item in spec[kind].items() if not wanted or name in wanted]

    def files(entry):
        return json.loads(get(f"https://api.polyhaven.com/files/{entry[2].get('asset', entry[1])}"))

    with ThreadPoolExecutor(4) as pool:
        jobs = [j for (kind, name, item), f in zip(items, pool.map(files, items)) for j in kinds[kind](name, item, f)]
        for line in pool.map(lambda j: save(*j), jobs):
            print(line)


if __name__ == "__main__":
    main()
