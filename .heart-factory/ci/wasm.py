"""Offline Heart steps. Only the publisher on Rocket can talk to the registry."""
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

SOURCE = Path("/work")
ROOT = Path("/tmp/src")
OUT = Path("/out")
STAGE = OUT / "stage"
TARGET = Path("/tmp/target")
WASM = "wasm32-unknown-unknown"
PLATFORMS = {"amd64": "x86_64-unknown-linux-musl", "arm64": "aarch64-unknown-linux-musl"}
GAMES = {"air-pocket": "static", "arcweld": "static", "paros": "rust"}


def run(directory, *args):
    print("+", directory.name, *args)
    subprocess.run(args, cwd=directory, check=True)


def cargo(directory, package, target):
    run(directory, "cargo", "build", "--locked", "--offline", "--release",
        "-p", package, "--target", target)
    return TARGET / target / "release" / package


def build():
    games = json.loads((SOURCE / "site/games.json").read_bytes())["games"]
    if len(games) != len(GAMES) or {g["name"]: g.get("server", "static") for g in games} != GAMES:
        raise ValueError("update the reviewed Games catalogue and publisher together")
    os.environ.update(CARGO_HOME="/tmp/cargo", CARGO_TARGET_DIR=str(TARGET),
                      CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER="rust-lld",
                      CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_LINKER="rust-lld")
    for folder in ("index", "cache"):
        shutil.copytree(Path("/usr/local/cargo/registry") / folder, Path("/tmp/cargo/registry") / folder)
    for folder in ("site", "experiments"):
        shutil.copytree(SOURCE / folder, ROOT / folder,
                        ignore=shutil.ignore_patterns("node_modules", "target", "dist", ".git"))
    site = ROOT / "site"
    template = site / "nginx/default.conf.template"
    portal = STAGE / "portal"
    (portal / "html").mkdir(parents=True)
    run(ROOT, "node", site / "portal/build.mjs", site / "games.json",
        portal / "html", template, portal / "default.conf.template")
    for name, server in GAMES.items():
        game = ROOT / "experiments" / name
        web = game / "web"
        seed = Path("/opt/seeds") / name / "web"
        for manifest in ("package.json", "package-lock.json"):
            if (web / manifest).read_text() != (seed / manifest).read_text():
                raise ValueError(f"refresh offline dependencies for {name}")
        shutil.copytree(seed / "node_modules", web / "node_modules", symlinks=True)
        package = name.replace("-", "_")
        wasm = cargo(game, package + "_web", WASM).with_suffix(".wasm")
        run(web, "wasm-bindgen", "--target", "web", "--out-dir", "src/wasm",
            "--out-name", "game", wasm)
        if name == "paros":
            run(web, "npm", "run", "world")
        run(web, "node_modules/.bin/tsc", "--noEmit")
        run(web, "node_modules/.bin/vite", "build")
        modules = list((web / "dist").rglob("*.wasm"))
        if not modules:
            raise ValueError(f"missing WebAssembly for {name}")
        for module in modules:
            run(web, "node", "-e", "if (!WebAssembly.validate(require('fs').readFileSync(process.argv[1]))) process.exit(1)", module)
        dest = STAGE / name
        shutil.copytree(web / "dist", dest / "html" / name)
        if server == "rust":
            os.environ["CARGO_PROFILE_RELEASE_STRIP"] = "true"
            for arch, target in PLATFORMS.items():
                binary = cargo(game, package + "_server", target)
                folder = dest / "bin" / arch
                folder.mkdir(parents=True)
                shutil.copyfile(binary, folder / "server")
        else:
            (dest / "default.conf.template").write_text("".join(
                line for line in template.read_text().splitlines(True) if "@GAME_ROUTES@" not in line))


def package():
    # Deterministic application files. Rocket supplies the approved bases and image config.
    path = Path("/tmp/sites.gz")
    with gzip.GzipFile(str(path), "wb", mtime=0) as compressed, tarfile.open(
            fileobj=compressed, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
        for file in sorted(STAGE.rglob("*")):
            if file.is_symlink() or not (file.is_dir() or file.is_file()):
                raise ValueError("expected regular output")
            if file.is_file():
                entry = tarfile.TarInfo(file.relative_to(STAGE).as_posix())
                entry.size = file.stat().st_size
                with file.open("rb") as stream:
                    archive.addfile(entry, stream)
    images = OUT / "images"
    images.mkdir()
    with path.open("rb") as stream:
        i = 0
        while chunk := stream.read(16 * 1024**2):
            if i == 8:
                raise ValueError("application bundle exceeds 128 MiB")
            part = images / f"games-{i:02}.part"
            part.write_bytes(chunk)
            print(part.name, len(chunk), "bytes")
            i += 1


if __name__ == "__main__":
    {"build": build, "oci": package}[sys.argv[1]]()
