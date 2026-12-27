#!/usr/bin/env python3
"""Build the Kodi repository that GitHub Pages serves (run by .github/workflows/publish.yml).

  dist/
    addons.xml, addons.xml.md5
    index.html                                   (Kodi can browse it as a file source; it lists only the repository's
                                                  zip: a skin installed from its own zip gets none of the add-ons
                                                  here that it needs, "failed to find dependency plugin.video.ppgrid")
    repository.nocturne.custom.zip                (install this once: "Install from zip file"; no version in
                                                  the name, so nobody mistakes it for an old build)
    <addon id>/<addon id>-<ver>.zip              (what Kodi downloads to install / update; the KEEP versions before it
                                                  stay too: a Kodi that read addons.xml before a push asks for those)
    <addon id>/<icon, fanart, screenshots>       (at the paths addon.xml gives them, for Kodi's add-on browser)

Every add-on's version is rewritten to MAJOR.MINOR.<BUILD_NUMBER> so every push is a newer release for all
of them (the addon.xml files in git keep x.y.0; only these built zips carry real versions).

Usage: BUILD_NUMBER=42 python3 tools/build_repo.py
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
ADDONS = ["skin.passepartout.custom", "skin.sixdegrees.custom", "skin.daylight.custom", "skin.majan.custom", "plugin.video.ppgrid", "script.watchparty", "repository.nocturne.custom"]
SKIP = {".DS_Store"}
SITE = "https://animate98.github.io/kodi-custom-skins"
KEEP = 5
VERSION_RE = re.compile(r'(<addon\b[^>]*\bversion=")([^"]+)(")')


def addon_xml(addon: str, build: str) -> tuple[str, str]:
    text = (ROOT / addon / "addon.xml").read_text(encoding="utf-8")
    if build:
        base = VERSION_RE.search(text).group(2).split(".")
        text = VERSION_RE.sub(lambda m: f"{m.group(1)}{base[0]}.{base[1]}.{build}{m.group(3)}", text, count=1)
    return text, VERSION_RE.search(text).group(2)


def zip_addon(addon: str, text: str, version: str) -> Path:
    out = DIST / addon / f"{addon}-{version}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted((ROOT / addon).rglob("*")):
            if path.is_dir() or path.name in SKIP:
                continue
            rel = path.relative_to(ROOT)
            if rel.as_posix() == f"{addon}/addon.xml":
                z.writestr(rel.as_posix(), text)
            else:
                z.write(path, rel.as_posix())
    return out


def keep_older(addon: str, version: str) -> list[str]:
    """the versions published before this one, taken from the site as it is now"""
    base, build = version.rsplit(".", 1)
    kept = []
    for n in range(int(build) - 1, max(int(build) - 1 - KEEP, 0), -1):
        name = f"{addon}-{base}.{n}.zip"
        try:
            with urllib.request.urlopen(f"{SITE}/{addon}/{name}", timeout=30) as r:
                (DIST / addon / name).write_bytes(r.read())
            kept.append(str(n))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                print(f"  {name}: {e}")
        except OSError as e:                # never a reason not to publish
            print(f"  {name}: {e}")
    return kept


def main() -> None:
    build = os.environ.get("BUILD_NUMBER", "")
    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir()
    entries = []
    for addon in ADDONS:
        text, version = addon_xml(addon, build)
        out = zip_addon(addon, text, version)
        for asset in re.findall(r"<(?:icon|fanart|screenshot)>([^<]+)<", text):
            (out.parent / asset).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / addon / asset, out.parent / asset)
        kept = keep_older(addon, version) if build else []
        entries.append(re.sub(r"^<\?xml[^>]*\?>\s*", "", text).strip())
        if addon.startswith("repository."):
            shutil.copy(out, DIST / f"{addon}.zip")
        print(f"{addon} {version}" + (f" (and {', '.join(kept)})" if kept else ""))
    addons = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n' + "\n".join(entries) + "\n</addons>\n"
    (DIST / "addons.xml").write_text(addons, encoding="utf-8")
    (DIST / "addons.xml.md5").write_text(hashlib.md5(addons.encode("utf-8")).hexdigest(), encoding="utf-8")
    links = [f"{addon}.zip" for addon in ADDONS if addon.startswith("repository.")]
    (DIST / "index.html").write_text(
        "<!doctype html><html><body>\n" + "\n".join(f'<a href="{l}">{l}</a><br>' for l in links) + "\n</body></html>\n")


if __name__ == "__main__":
    main()
