"""Build georeferenced Landscape rasters for the current mountain."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[3] / "Saved/Maps/Alpes"
WMS = "https://data.geopf.fr/wms-r/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap"
REGION = "RGEALTI-MNT_PYR-ZIP_FXX_LAMB93_WMS"
LOCAL = "IGNF_LIDAR-HD_MNT_ELEVATION.ELEVATIONGRIDCOVERAGE.LAMB93"
ORTHO = "ORTHOIMAGERY.ORTHOPHOTOS"
# Pixel centres in Lambert-93. Rows run south, columns east.
WEST, NORTH = 942944, 6444887
LEFT, TOP = 945940, 6438152


def fetch(name, layer, w, h, box, offline):
    photo = layer == ORTHO
    fmt = "image/jpeg" if photo else "image/x-bil%3Bbits%3D32"
    crs = "IGNF:LAMB93" if layer == REGION else "EPSG:2154"
    url = (f"{WMS}&LAYERS={layer}&STYLES=&CRS={crs}&FORMAT={fmt}"
           f"&WIDTH={w}&HEIGHT={h}&BBOX=" + ",".join(map(str, box)))
    path = OUT / name

    def read(p):
        if photo:
            with Image.open(p) as im:
                if im.size != (w, h) or im.format != "JPEG":
                    raise ValueError(name)
                im.load()
                return im.copy()
        if p.stat().st_size != 4 * w * h:
            raise ValueError(f"Truncated WMS response {name}")
        z = np.fromfile(p, "<f4").reshape(h, w)
        if not ((z > 500) & (z < 4200)).all():
            raise ValueError(f"Missing or invalid terrain {name}")
        return z

    try:
        data = read(path)
    except (OSError, ValueError):
        if offline:
            raise
        temp = path.with_suffix(".part")
        subprocess.run(["curl.exe", "-fsSL", "--retry", "3", "--max-time", "180",
                        url, "-o", str(temp)], check=True)
        data = read(temp)
        temp.replace(path)
    return data, dict(file=name, url=url, sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def rasters(offline):
    jobs = []
    for j in range(3):
        for i in range(3):
            w, h = 336 + (i == 2), 252 + (j == 2)
            a, d = WEST - 7 + 4704*i, NORTH + 7 - 3528*j
            jobs.append((f"overview{j*3+i}.bil", REGION, w, h, (a, d-14*h, a+14*w, d)))
    jobs.extend([
        ("gardenHD.bil", LOCAL, 505, 505, (945939.5, 6437647.5, 946444.5, 6438152.5)),
        ("region.jpg", ORTHO, 2016, 1512, (WEST, NORTH-10584, WEST+14112, NORTH)),
    ])
    with ThreadPoolExecutor(4) as pool:
        data, sources = zip(*pool.map(lambda args: fetch(*args, offline), jobs))
    region = np.block([list(data[k:k+3]) for k in (0, 3, 6)])
    return region, *data[9:], sources


def landscape(name, z, west, north, step, base, scale):
    # UE decodes unsigned Landscape heights as (sample-32768)*ZScale/128 cm.
    raw = np.rint((z.astype(float)-base)*12800/scale + 32768)
    if raw.min() < 0 or raw.max() > 65535:
        raise ValueError("Landscape height clipping")
    file = OUT / (name + ".r16")
    raw.astype("<u2").tofile(file)
    decoded = (np.fromfile(file, "<u2").reshape(z.shape).astype(float)-32768)*scale/12800+base
    error = float(np.abs(decoded-z).max())
    if error > scale/25600 + 1e-6:
        raise ValueError("R16 round-trip failed")
    return dict(file=file.name, vertices_xy=list(z.shape[::-1]), nw_vertex_2154_m=[west, north],
                scale_xyz=[100*step, 100*step, scale], z_origin_cm=base*100,
                elevation_m=[float(z.min()), float(z.max())], max_error_m=error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    region, _, _, sources = rasters(args.offline)
    maps = [landscape("LesDeuxAlpes", region, WEST, NORTH, 14, 2200, 640)]
    manifest = dict(credit="IGN France / Géoplateforme, 2026-12-12 research snapshot",
                    crs="EPSG:2154", axes="columns east, rows south", rasters=maps,
                    sources=sources)
    (OUT/"Sources.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf8")
    print(maps)
