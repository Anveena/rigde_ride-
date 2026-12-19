"""Run the snow skills' GLB evidence pass. Use the Blender Python with python-fcl installed.

From the project root: python Scripts/Validation/review_snow.py Ski06 --batch study-01
Supply BLENDER_EXE or --blender. PYTHONPATH may point to compatible local wheels.
Review the images against the corresponding Research folder separately.
"""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

SKILLS = Path(".agents/skills")
sys.path.insert(0, str((SKILLS / "ridge-model-fidelity-qa/scripts").resolve()))
from check_views import check, png_size

SAMPLES = {"Snowboard01", "Ski02"}


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def validate_fit(asset, folder, ski):
    measures = json.loads((folder / "measure.json").read_text(encoding="utf8"))
    if measures["sha256"] != hashlib.sha256(asset.read_bytes()).hexdigest():
        raise ValueError(f"Stale geometry evidence for {asset}")
    return measures["L"] if ski else measures


def review(name, blender, batch, goofy=None, measure_only=False):
    if not re.fullmatch(r"(Ski|Snowboard)\d{2,}", name) or not re.fullmatch(r"[a-zA-Z0-9][\w-]*", batch):
        raise ValueError("Expected a snow ID and a unique batch name")
    ski = name.startswith("Ski")
    root = Path("Assets/Vehicles") / ("Skis" if ski else "Snowboards") / name
    asset = root / "Export" / (name + ".glb")
    dest = Path("Saved/Reports/Assets") / name / batch
    fit = dest.with_name(batch + "-fit")
    if dest.exists() or fit.exists():
        raise FileExistsError(f"Choose a fresh batch name for {name}")
    if not asset.is_file():
        raise FileNotFoundError(asset)
    before = hashlib.sha256(asset.read_bytes()).hexdigest()
    cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1"]
    if os.environ.get("PYTHONPATH"):
        cmd += ["--python-use-system-env"]
    script = "inspect_hero.py" if ski else "inspect_xv.py"
    inspect = cmd + ["-P", Path("Scripts/Validation") / script, "--"]
    if name not in SAMPLES:
        inspect.append("--catalog")
    if ski:
        inspect.append("--sweep")
    options = [] if measure_only else ["--product"]
    subprocess.run(inspect + ["--asset", asset, "--output", fit] + options, check=True)
    metrics = validate_fit(asset, fit, ski)
    if goofy and not ski:
        alt = goofy / asset.name
        other = dest.with_name(batch + "-goofy")
        subprocess.run(inspect + ["--asset", alt, "--output", other], check=True)
        mirrored = validate_fit(alt, other, ski)
        if metrics["stance"] != "Regular" or mirrored["stance"] != "Goofy":
            raise ValueError("Wrong stances")
        if metrics["mount"] != mirrored["mount"]:
            raise ValueError("Stance swap changed mount")
        for prop in ("length_mm", "widths_mm", "stance_cm"):
            values, alternate = metrics[prop], mirrored[prop]
            if not isinstance(values, list):
                values, alternate = [values], [alternate]
            if any(not math.isclose(x, y, abs_tol=0.001) for x, y in zip(values, alternate, strict=True)):
                raise ValueError(f"Stance swap changed {prop}")
    if measure_only:
        return
    render = cmd + [
        "-P",
        "Scripts/Validation/render_model_review.py",
        "--",
        "--asset",
        asset,
        "--output",
        dest,
        "--preset",
        "snow",
        "--forward=-Y",
    ]
    for side in ["L", "R"] if ski else ["Front", "Rear"]:
        for part in ("Binding_", "BootSole_", "Toe_", "Heel_"):
            render += ["--measure-node", part + side]
    subprocess.run(render, check=True)
    with (dest / "inspect.json").open("wb") as fp:
        subprocess.run(
            [sys.executable, SKILLS / "ridge-model-capability-qa/scripts/inspect_asset.py", asset],
            stdout=fp,
            check=True,
        )
    result = check(asset, dest, "snow", "full")
    if before != result["source_sha256"]:
        raise ValueError("Asset changed while rendering")
    extras = "sole binding product " + (
        "L_top L_base R_top R_base shovels tails toe heel cross daffy spread"
        if ski
        else "inserts highback stitch ladder studio bare " + ("size" if name in SAMPLES else "tail")
    )
    result["extra_views"] = extras.split()
    for view in result["extra_views"]:
        if png_size(fit / (view + ".png")) != [3840, 2160]:
            result["issues"].append(f"{view} detail size")
    save(dest / "check.json", result)
    if result["issues"]:
        raise ValueError(result["issues"])
    print(f"{name} {before[:12]} {metrics['length_mm']:.1f} mm, 10+{len(result['extra_views'])} views")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", nargs="+")
    parser.add_argument("--blender", default=os.environ.get("BLENDER_EXE", "blender"))
    parser.add_argument("--batch", required=True)
    parser.add_argument(
        "--goofy", type=Path, help="Directory with optional alternate SnowboardNN.glb files"
    )
    parser.add_argument("--measure-only", action="store_true")
    args = parser.parse_args()
    for name in args.assets:
        review(name, args.blender, args.batch, args.goofy, args.measure_only)


if __name__ == "__main__":
    main()
