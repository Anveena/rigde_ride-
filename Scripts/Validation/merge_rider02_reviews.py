"""Join separately rendered Rider02 candidates only when capture settings match."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import zipfile


def merge(paths, destination):
    runs = [json.loads((p / "report.json").read_text(encoding="utf-8")) for p in paths]
    merged = copy.deepcopy(runs[0])
    job = merged["input"]
    phase = job["phase"]
    if phase not in ("studio", "neutral") or len(merged["views"]) != (15 if phase == "studio" else 2):
        raise ValueError("Missing required views")
    merged.update(run="+".join(r["run"] for r in runs), assets={}, capture_runs={})
    job.update(assets=[], counts={})
    files = []
    for path, run in zip(paths, runs):
        config = run["input"]
        if run["status"] != "complete" or len(run["assets"]) != 1:
            raise ValueError(path)
        for k in ("views", "resolution", "light_multiplier", "rect_lights", "exposure_offset"):
            if run.get(k) != merged.get(k):
                raise ValueError((path, k))
        if {k: v for k,v in config.items() if k not in ("assets","counts")} != {
                k: v for k,v in job.items() if k not in ("assets","counts")}:
            raise ValueError("Different job settings")
        label, asset = next(iter(run["assets"].items()))
        if label in merged["assets"] or len(asset["points"]) != 125 or not asset["force_mip_streaming"]:
            raise ValueError(label)
        name = "Rider02" + label.upper()
        archive = Path(__file__).resolve().parents[2] / "Assets/Characters/Rider02/Source" / (name+".zip")
        with zipfile.ZipFile(archive) as z:
            if hashlib.sha256(z.read(name+".uasset")).hexdigest() != asset["sha256"]:
                raise ValueError(archive)
        for view in run["views"]:
            filename = asset["images"][view[0]]
            if filename != f"{label}-{view[0]}.png":
                raise ValueError(filename)
            with (path / filename).open("rb") as f:
                if f.read(24)[16:] != bytes.fromhex("00000f0000000870"):
                    raise ValueError(filename)
            files.append(path / filename)
        merged["capture_runs"][label] = run["run"]
        merged["assets"][label] = asset
        job["assets"].extend(config["assets"])
        job["counts"].update(config["counts"])
        base = next(iter(merged["assets"].values()))
        if asset["body_targets"] != base["body_targets"]:
            raise ValueError("Body changed")
        for mesh, metrics in base["meshes"].items():
            for k in ("vertices", "triangles", "material_slots"):
                if asset["meshes"][mesh][k] != metrics[k]:
                    raise ValueError((label, mesh, k))
        for region, indices in job["regions"].items():
            pairs = [(asset["points"][i], base["points"][i]) for i in indices]
            mm = round(10*max(math.dist(x,y) for x,y in pairs), 3)
            forward = round(10*sum(x[1]-y[1] for x,y in pairs)/len(pairs), 3)
            asset["change_from_baseline"][region] = dict(max_displacement_mm=mm, mean_forward_change_mm=forward)
            limit = job.get("displacement_limits_mm", {}).get(region)
            if limit and mm > limit:
                asset["review_flags"].append(f"{region}: exceeds {limit} mm displacement")
    destination.mkdir(parents=True, exist_ok=False)
    for file in files:
        shutil.copyfile(file, destination / file.name)
    (destination/"report.json").write_text(json.dumps(merged, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    merge([args.baseline, args.candidate], args.destination)
