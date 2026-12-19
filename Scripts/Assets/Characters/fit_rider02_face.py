"""Derive bounded, symmetric MetaHuman targets from matched frontal observations."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Scripts/Validation"))
import compare_rider02_faces as qa


def fit(photo, frame, points):
    # Only estimate x/z from frontal evidence. Depth corrections are small art
    # constraints to avoid exaggerating the cheek ridge in three-quarter views.
    targets = {}
    scale = (points[19][0] - points[42][0]) / 100

    def shift(ids, axis=1):
        delta = np.median(photo[:, ids, axis] - frame[:, ids, axis], axis=0)
        return -float(np.mean(delta)) * scale

    def spread(left, right):
        return (shift([left], 0) - shift([right], 0)) / 2

    def pair(a, b, wide, forward, up):
        targets[a] = (-wide, forward, up)
        targets[b] = (wide, forward, up)

    # Soften the lower angle and place most of the extra width at eye level.
    wide = np.clip(spread(234, 454), -.20, .26)
    jaw = np.clip(spread(172, 397), -.13, .14)
    pair(69, 73, wide*.88, .02, 0)
    pair(115, 116, wide*.64, 0, 0)
    pair(64, 22, wide*.78, -.14, .04)
    pair(91, 90, wide*.49, -.06, .12)
    pair(2, 28, jaw*.30, .08, .12)
    pair(98, 99, -.10, -.03, .18)
    pair(1, 27, -.16, .01, .15)
    pair(61, 41, jaw*.55, .09, .16)
    chin = np.clip(shift([152, 148, 377]), -.13, .14)
    pair(119, 120, spread(176, 400)*.52, .01, chin)
    targets[60] = (0, -.03, chin*.85)
    nose = np.clip(shift([2, 1, 98, 327]), -.25, .32)
    targets[62] = (.04, -.13, nose*.80)
    targets[63] = (0, -.02, nose)
    pair(65, 43, spread(98, 327)*.48, .03, nose*.83)
    pair(97, 96, .035, -.08, nose*.74)
    pair(110, 109, .025, .01, nose*.86)
    pair(68, 72, .045, .07, nose*.61)
    targets[5] = (0, -.05, nose*.43)
    mouth = np.clip(shift([13, 14]), -.15, .18)
    outer = np.clip(shift([61, 291]), -.10, .21)
    pair(46, 30, spread(61, 291)*.5, -.09, outer)
    pair(47, 32, .015, .02, mouth*1.18)
    pair(45, 29, .015, .01, mouth*1.13)
    pair(8, 15, .01, .04, mouth*1.1)
    pair(10, 16, .09, .19, outer*1.1)
    targets[48] = (0, .01, mouth*.7)
    targets[4] = (0, .01, mouth*.8)
    targets[3] = (0, .01, mouth*.76)
    # No eye spacing adjustment. Eyebrows follow the outer features only.
    pair(76, 24, -.09, -.04, shift([70, 300])*.46)
    pair(9, 25, -.075, .02, shift([105, 334])*.48)
    return {str(k): [round(float(np.clip(x, -.32, .32)), 5) for x in v] for k,v in targets.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path, help="UE 4K neutral-expression skin trial, V18")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = qa.read_json(args.review / "report.json")
    data = report["assets"]["v18"]
    if report["status"] != "complete" or not data["force_mip_streaming"] or len(data["points"]) != 125:
        raise ValueError("Invalid input batch")
    frame = args.review / data["images"]["front"]
    inputs = list(qa.sources(args.review, [])) + [("trial", frame.resolve())]
    models = ROOT / "Saved/Work/Assets/Characters/Rider02Study/FaceQA/Models"
    for name, digest in qa.MODELS.items():
        if qa.sha((models / name).read_bytes()) != digest:
            raise ValueError(name)
    _, p, meta, providers, _ = qa.extract(models, inputs)
    target = fit(p["03"], p["trial"], data["points"])
    output = dict(version="v19", parent=data["sha256"], units="cm", delta=target,
                  photo=meta["03"]["sha256"], frame=meta["trial"]["sha256"], providers=providers)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print("Targets", len(target), "GPU", providers, "tip", target["62"], "corners", target["46"])


if __name__ == "__main__":
    main()
