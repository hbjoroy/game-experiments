"""Fetches the motion capture takes that assets/source/motion.json names into assets/cache/cmu/.

    python3 assets/scripts/fetch_cmu.py [source.json] [cache folder]

The takes come from Carnegie Mellon University's motion capture database (http://mocap.cs.cmu.edu),
here from a copy that has them as one small .glb per take. CMU's terms: free for any use, also in
products, but the data itself may not be resold. docs/people.md has the credit line they ask for.
"""

import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def fetch(url: str, path: str) -> int:
    request = urllib.request.Request(url, headers={"User-Agent": "asset-fetch/1.0"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        data = reply.read()
    if data[:4] != b"glTF":
        raise SystemExit(f"{url} is not a .glb")
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


def main() -> None:
    source = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "source", "motion.json")
    cache = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "..", "cache", "cmu")
    with open(source, encoding="utf-8") as f:
        recipe = json.load(f)
    os.makedirs(cache, exist_ok=True)
    for take, name in recipe["takes"].items():
        path = os.path.join(cache, f"{take}.glb")
        if not os.path.exists(path):
            url = f"{recipe['source']}{name}/{name}_skeleton.glb"
            print(f"cmu: {name}: {fetch(url, path) // 1024} kB")


main()
