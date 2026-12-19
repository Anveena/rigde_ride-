"""Local static likeness QA. No network calls, saved embeddings or photo exports."""
import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path
import tempfile
import zipfile

import cv2 as cv
import mediapipe as mp
import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "Saved/Reports/Assets/Rider02MetaHuman"
REF = ROOT / "Research/Characters/Bikes/Jackson Goldstone"
MODELS = {
    "yunet.onnx": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    "sface.onnx": "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    "landmarker.task": "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
}
PHOTOS = ("01", "03", "04", "06")
LIGHTS = ("Studio", "Neutral")
REGIONS = {
    "brows": [70, 63, 105, 66, 107, 55, 65, 52, 53, 46, 336, 296, 334, 293, 300, 276, 283, 282, 295, 285],
    "eyes": [33, 160, 159, 158, 133, 153, 145, 144, 362, 385, 386, 387, 263, 373, 374, 380],
    "nose": [168, 6, 197, 195, 5, 4, 1, 2, 98, 327, 129, 358],
    "lips": [61, 37, 0, 267, 291, 314, 17, 84, 13, 14, 78, 308],
    "jaw": [234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288, 361, 323, 454],
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sources(batch, versions):
    refs = {r["file"][:2]: r for r in read_json(REF / "sources.json")}
    for name in PHOTOS:
        row = refs[name]
        path = REF / row["file"]
        if sha(path.read_bytes()) != row["sha256"]:
            raise ValueError(path)
        yield name, path
    for version in versions:
        label = "Rider02" + version.upper()
        with zipfile.ZipFile(ROOT / "Assets/Characters/Rider02/Source" / (label + ".zip")) as z:
            asset_hash = sha(z.read(label + ".uasset"))
        for light in LIGHTS:
            folder = batch / light
            report = read_json(folder / "report.json")
            asset = report["assets"][version]
            if (report["status"] != "complete" or asset["sha256"] != asset_hash
                    or report["input"]["phase"] != light.lower()
                    or report["views"][0][:4] != ["front", 1, 90, 120]):
                raise ValueError((folder, version))
            yield version + "-" + light, folder / asset["images"]["front"]


def detect(detector, im):
    h, w = im.shape[:2]
    size = np.rint(np.array([w, h]) * (960 / max(w, h))).astype(int)
    small = cv.resize(im, tuple(size), interpolation=cv.INTER_LINEAR)
    detector.setInputSize(tuple(size))
    _, faces = detector.detect(small)
    if faces is None:
        raise ValueError("No valid frontal face")
    faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
    if len(faces) > 1 and np.prod(faces[1][2:4]) > .25 * np.prod(faces[0][2:4]):
        raise ValueError("Ambiguous foreground")
    face = faces[0].copy()
    face[:14].reshape(-1, 2)[:] *= np.array([w, h]) / size
    return face


def geometry(landmarker, im, face, margin):
    x, y, w, h = face[:4]
    scale = 512 / (max(w, h) * margin)
    transform = np.array([[scale, 0, 256 - (x + w/2) * scale],
                          [0, scale, 256 - (y + h/2) * scale]], dtype=np.float32)
    crop = cv.warpAffine(im, transform, (512, 512))
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv.cvtColor(crop, cv.COLOR_BGR2RGB))
    result = landmarker.detect(image)
    if len(result.face_landmarks) != 1 or len(result.face_landmarks[0]) != 478:
        raise ValueError("Landmark extraction failed")
    pts = np.array([(p.x, p.y) for p in result.face_landmarks[0]])
    # Eye corner midpoints, not gaze direction. Remove only roll, uniform scale and translation.
    left, right = pts[[33, 133]].mean(0), pts[[362, 263]].mean(0)
    delta = right - left
    dx, dy = delta
    if dx <= 0:
        raise ValueError("Invalid eye order")
    return (pts - (left + right) / 2) @ np.array([[dx, -dy], [dy, dx]]) / (delta @ delta) * 100


def extract(models, inputs):
    detector = cv.FaceDetectorYN.create(str(models / "yunet.onnx"), "", (320, 320), .8)
    aligner = cv.FaceRecognizerSF.create(str(models / "sface.onnx"), "")
    options = mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(models / "landmarker.task")), num_faces=1)
    vectors, points, audit = {}, {}, {}
    low = {}
    if "DmlExecutionProvider" not in ort.get_available_providers():
        raise RuntimeError("Install onnxruntime-directml for the GPU test")
    opts = ort.SessionOptions()
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opts.enable_mem_pattern = False
    opts.log_severity_level = 3
    opts.enable_profiling = True
    with tempfile.TemporaryDirectory() as tmp, mp.tasks.vision.FaceLandmarker.create_from_options(options) as lm:
        opts.profile_file_prefix = str(Path(tmp) / "sface")
        net = ort.InferenceSession(str(models / "sface.onnx"), sess_options=opts,
                                   providers=[("DmlExecutionProvider", {"device_id": 0}), "CPUExecutionProvider"])
        for name, path in inputs:
            raw = path.read_bytes()
            im = cv.imdecode(np.frombuffer(raw, np.uint8), cv.IMREAD_COLOR)
            if im is None or (name not in PHOTOS and im.shape[:2] != (2160, 3840)):
                raise ValueError(path)
            face = detect(detector, im)
            aligned = aligner.alignCrop(im, face)
            blob = cv.dnn.blobFromImage(aligned, swapRB=True)
            v = net.run(None, {net.get_inputs()[0].name: blob})[0].ravel()
            vectors[name] = v / np.linalg.norm(v)
            cpu = aligner.feature(aligned).ravel()
            agreement = float(vectors[name] @ (cpu / np.linalg.norm(cpu)))
            if not agreement > .999:
                raise RuntimeError((name, "GPU / OpenCV cross-check", agreement))
            points[name] = np.array([geometry(lm, im, face, m) for m in (1.4, 1.6, 1.8)])
            audit[name] = dict(file=path.relative_to(ROOT).as_posix(), sha256=sha(raw),
                               confidence=float(face[-1]), face_px=face[:4].round().tolist(),
                               cpu_cosine=agreement)
            if name not in PHOTOS:
                # Repeat the whole detection and alignment pipeline at the primary photo's face size.
                ratio = audit["03"]["face_px"][2] / float(face[2])
                small = cv.resize(im, None, fx=ratio, fy=ratio, interpolation=cv.INTER_AREA)
                low_face = detect(detector, small)
                low[name] = np.array([geometry(lm, small, low_face, m) for m in (1.4, 1.6, 1.8)])
                audit[name]["low_face_px"] = low_face[:4].round().tolist()
                low_crop = aligner.alignCrop(small, low_face)
                reduced = net.run(None, {net.get_inputs()[0].name: cv.dnn.blobFromImage(low_crop, swapRB=True)})[0].ravel()
                reduced /= np.linalg.norm(reduced)
                audit[name]["low_photo_cosines"] = [float(reduced @ vectors[k]) for k in PHOTOS]
        events = read_json(Path(net.end_profiling()))
        providers = {}
        for event in events:
            key = event.get("args", {}).get("provider")
            if key:
                providers[key] = providers.get(key, 0) + 1
        if not providers.get("DmlExecutionProvider"):
            raise RuntimeError("No profiled DirectML kernels")
    return vectors, points, audit, providers, low

def plot_review(report, points, versions, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    plt.rcParams.update({"font.family": ["Microsoft YaHei", "DejaVu Sans"], "font.size": 11,
                         "text.color": "#193144", "axes.unicode_minus": False})
    navy, blue, coral, gray = "#193144", "#007975", "#c3562c", "#687985"
    fig = plt.figure(figsize=(13, 7.4), facecolor="white")
    fig.text(.05, .92, "Rider02    /    正面比例复核", fontsize=21, weight="bold")
    fig.text(.05, .86, "以双眼内外眼角中点间距为 100，校正平移、缩放和头部倾斜。轮廓为二维估计。", color=gray)
    ax = fig.add_axes([.04, .125, .41, .63])
    ax.set_aspect("equal")
    ax.set_xlim(-135, 135)
    ax.set_ylim(200, -54)
    ax.axis("off")
    ax.axhline(0, color="#cfd9e1", lw=1, ls="--")
    ax.axvline(0, color="#cfd9e1", lw=1, ls="--")
    groups = [REGIONS["jaw"], [70, 63, 105, 66, 107, 55, 65, 52, 53, 46, 70],
              [336, 296, 334, 293, 300, 276, 283, 282, 295, 285, 336],
              REGIONS["eyes"][:8]+[33], REGIONS["eyes"][8:]+[362],
              [168, 6, 197, 195, 5, 4, 1], [129, 98, 2, 327, 358],
              REGIONS["lips"][:8]+[61], [61, 78, 13, 308, 291]]
    baseline, candidate = versions
    model = np.concatenate([points[candidate + "-" + light] for light in LIGHTS]).mean(0)
    for arr, color, style in [(points["03"].mean(0), navy, "--"), (model, coral, "-")]:
        for ids in groups:
            ax.plot(*arr[ids].T, color=color, lw=1.65, ls=style)
    ax.legend([Line2D([0],[0],color=navy,ls="--"),Line2D([0],[0],color=coral)],
              ["UCI 无帽照 03", candidate.upper()], ncol=2, frameon=False, loc="lower center",
              bbox_to_anchor=(.5, 1))
    fig.text(.50, .775, "各区域关键点平均距离    /    越小越接近参考", fontsize=14, weight="bold")
    ax = fig.add_axes([.56, .345, .36, .38])
    for i, (version, color) in enumerate(zip(versions, (gray, blue))):
        vals = [report["landmark_error"][version][k][0] for k in REGIONS]
        bars = ax.barh(np.arange(5) + (i-.5)*.34, vals, height=.26, color=color, label=version.upper())
        ax.bar_label(bars, fmt="%.2f", padding=6, fontsize=10)
    ax.set_xlim(0, max(9, ax.get_xlim()[1] + .6))
    ax.set_yticks(range(5), ["眉毛", "眼周", "鼻部", "口唇", "下颌"])
    ax.invert_yaxis()
    ax.tick_params(length=0, pad=12, labelcolor=navy)
    ax.set_xticks([])
    ax.spines[:].set_visible(False)
    ax.legend(frameon=False, ncol=2, loc="upper left", bbox_to_anchor=(-.04, .01))
    fig.text(.50,.20,"SFace 特征余弦均值    /    越高越接近",fontsize=13,weight="bold")
    for i,(label,val) in enumerate([(k.upper(),report["cosine"][k]["summary"][0]) for k in versions]
                                   + [("照片互比",report["photo_baseline"][0])]):
        fig.text(.50+.153*i,.137,f"{label}    {val:.3f}",color=[gray,blue,navy][i],fontsize=13)
    fig.text(.05,.045,"两套灯光  ·  三档裁切  ·  眼周参与对齐，误差会偏小。特征比较使用四张照片，分值不能换算成人像还原百分比。",fontsize=10,color=gray)
    fig.savefig(path, dpi=145)
    plt.close(fig)


def measures(p):
    def width(a, b):
        return abs(p[:, b, 0] - p[:, a, 0])

    def height(a, b):
        return p[:, b, 1] - p[:, a, 1]

    return {
        "brow_height": -p[:, [105, 334], 1].mean(1),
        "eye_open": (height(159, 145) + height(386, 374)) / 2,
        "eye_width": (width(33, 133) + width(362, 263)) / 2,
        "nose_width": width(98, 327), "nose_base": p[:, 2, 1],
        "mouth_width": width(61, 291), "lower_lip": height(14, 17),
        "mouth_level": p[:, [13, 14], 1].mean(1),
        "smile_lift": p[:, [13, 14], 1].mean(1) - p[:, [61, 291], 1].mean(1),
        "cheek_width": width(234, 454), "jaw_width": width(172, 397),
        "chin_level": p[:, 152, 1], "chin_width": width(176, 400),
    }


def stats(a):
    return [round(float(x), 4) for x in (np.mean(a), np.min(a), np.max(a))]


def compare(v, p, versions):
    scores, errors, sizes = {}, {}, {}
    target = p["03"]
    for ver in versions:
        keys = [ver + "-" + light for light in LIGHTS]
        pairs = [[float(v[key] @ v[ref]) for ref in PHOTOS] for key in keys]
        scores[ver] = dict(pairs=pairs, summary=stats(pairs), same_model=float(v[keys[0]] @ v[keys[1]]))
        sample = np.concatenate([p[key] for key in keys])
        errors[ver] = {name: stats(np.linalg.norm(sample[:, ids] - np.tile(target[:, ids], (2, 1, 1)),
                                                 axis=2).mean(axis=1)) for name, ids in REGIONS.items()}
        sizes[ver] = {name: stats(x) for name, x in measures(sample).items()}
    sizes["03"] = {name: stats(x) for name, x in measures(target).items()}
    real = {a+"-"+b: float(v[a] @ v[b]) for a, b in combinations(PHOTOS, 2)}
    return dict(photo_pairs=real, photo_baseline=stats(list(real.values())),
                cosine=scores, landmark_error=errors, measurements=sizes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, default=ROOT / "Saved/Work/Assets/Characters/Rider02Study/FaceQA/Models")
    parser.add_argument("--batch", type=Path, default=BASE / "20261212-v13")
    parser.add_argument("--versions", nargs=2, default=["v5", "v13"])
    parser.add_argument("--out", type=Path, default=BASE / "20261212-face")
    args = parser.parse_args()
    for name, expected in MODELS.items():
        if sha((args.models / name).read_bytes()) != expected:
            raise ValueError(name)
    versions = args.versions
    if versions[0] == versions[1] or any(not (v.startswith("v") and v[1:].isdigit()) for v in versions):
        parser.error("Pass two different vN versions")
    v, p, audit, providers, low = extract(args.models, sources(args.batch.resolve(), versions))
    report = compare(v, p, versions)
    report["low_resolution"] = compare(v, {**p, **low}, versions)["measurements"]
    report["photo_measurements"] = {
        k: {metric: stats(arr) for metric, arr in measures(p[k]).items()} for k in PHOTOS}
    report.update(images=audit, gpu_profile=providers, models=MODELS,
                  runtime=dict(opencv=cv.__version__, mediapipe=mp.__version__, ort=ort.__version__),
                  photo_order=PHOTOS, light_order=LIGHTS, geometry_target="03", regions=REGIONS,
                  margins=[1.4, 1.6, 1.8], summary_order=["mean", "min", "max"], eye_spacing=100)
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    plot_review(report, p, versions, args.out / "review.png")
    for key in ["photo_baseline","landmark_error"]:
        print(key,report[key])
    for k in report["measurements"]["03"]:
        print(k, *(report["photo_measurements"][x][k][0] for x in PHOTOS), report["measurements"][versions[1]][k][0], report["low_resolution"][versions[1]][k][0])


if __name__ == "__main__":
    main()
