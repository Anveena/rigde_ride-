"""Read GLBs back into a clean Blender scene, render and measure neutral assemblies."""

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from render_bike_color import render_color
from render_model_review import ORBIT_VIEWS, render_review

ROOT = HERE.parents[1]


def review(name, batch, quick):
    directory = ROOT / "Assets/Vehicles/Bikes" / name
    out = ROOT / "Saved/Reports/Assets" / name / batch
    asset = directory / "Export" / (name + ".glb")
    spec = directory / "Source/spec.json"
    s = json.loads(spec.read_text(encoding="utf-8-sig")) if spec.exists() else {}
    full_bike = not s.get("frameset")
    old = name == "Bike02" and not s
    front, rear = (
        ("29 inch front wheel", "27.5 inch rear wheel")
        if old
        else ("FrontAxle", "RearAxle")
    )
    targets = [front, rear] if full_bike else ["RearTriangle"]
    options = SimpleNamespace(
        asset=asset,
        output=out,
        preset="bike",
        forward="-Y",
        width=3840,
        height=2160,
        quick=quick,
        measure_node=targets,
        view=["left", "right", "front-right", "rear-left"] if quick else None,
    )
    render_review(options, ORBIT_VIEWS)
    scene = bpy.context.scene
    objects = scene.objects
    meta = json.loads((out / "render.json").read_text())
    nodes = {
        o.name: {
            "parent": o.parent.name if o.parent else None,
            "position_m": list(o.matrix_world.translation),
            "local_m": list(o.location),
            "axis": list(o.get("axis_blender", [])),
        }
        for o in objects
        if o.type == "EMPTY"
    }
    result = {
        "nodes": nodes,
        "triangles": sum(
            len(o.data.loop_triangles) for o in objects if o.type == "MESH"
        ),
        "bytes": asset.stat().st_size,
        "sha256": meta["source_sha256"],
    }
    issues = []
    if full_bike:
        f, r = (objects[k].matrix_world.translation for k in targets)
        wb = (r.y - f.y) * 1000
        expected = s.get("wheelbase", 1275 if old else 1260)
        z = [
            min(
                (o.matrix_world @ v.co).z
                for o in objects[k].children
                if o.type == "MESH"
                for v in o.data.vertices
            )
            * 1000
            for k in targets
        ]
        result.update(wheelbase_mm=wb, radii_mm=[f.z * 1000, r.z * 1000], ground_mm=z)
        if abs(wb - expected) > 0.1 or abs(r.x - f.x) > 0.001:
            issues.append("轮轴投影")
        if max(map(abs, z)) > 0.5:
            issues.append("空载接地")
        if s:
            parents = {
                front: "ForkSlider",
                "ForkSlider": "SteerPivot",
                rear: "RearTriangle" if s["travel"][1] else name,
                "Grip_L": "SteerPivot",
                "Grip_R": "SteerPivot",
                "SaddleContact": "SeatpostAxis",
            }
            for side in "LR":
                parents["PedalContact_" + side] = "Pedal_" + side
                parents["Pedal_" + side] = "CrankPivot"
            for child, parent in parents.items():
                if nodes.get(child, {}).get("parent") != parent:
                    issues.append(child)
            if s.get("shock") and not {"ShockMount_A", "ShockMount_B"} <= nodes.keys():
                issues.append("后胆眼")
            if max(abs(a - b) for a, b in zip(result["radii_mm"], s["radii"])) > 0.1:
                issues.append("轴高")
            if s.get("forkLabel") and not any(
                "Fork transfer" in o.name for o in objects
            ):
                issues.append("前叉印字")
        geometry = f"轴距 {wb:.2f} / 目标 {expected} mm，前后轴高 {1000 * f.z:.2f} / {1000 * r.z:.2f} mm，胎底 Z {z[0]:.3f} / {z[1]:.3f} mm"
    else:
        geometry = "仅车架组，无轮组接地检查"
    result["issues"] = issues
    if not quick:
        lens = scene.camera.data
        side = Vector((-1, 0, 0))
        oblique = Vector((-1, -0.64, 0.26)).normalized()

        def pos(key, default):
            return (
                objects[key].matrix_world.translation
                if key in objects
                else Vector(default)
            )

        views = {
            "drive": (
                pos("CrankPivot", (0, 0.18, 0.35)) + Vector((0, 0.05, 0.133)),
                side,
                0.99,
            )
        }
        if full_bike:
            fork = f + Vector((0, 0.103, 0.24))
            views.update(
                {
                    "fork": (fork, side, 1.12),
                    "fork-angle": (fork, oblique, 1.12),
                    "cockpit": (
                        pos("SteerPivot", (0, -0.27, 0.99)) + Vector((0, 0, 0.03)),
                        oblique,
                        1.03,
                    ),
                    "saddle": (
                        pos("SaddleContact", (0, 0.29, 0.89)) - Vector((0, 0, 0.084)),
                        oblique,
                        0.68,
                    ),
                }
            )
        for view, (center, axis, scale) in views.items():
            lens.ortho_scale = scale
            scene.camera.location = center + axis * 3
            scene.camera.rotation_euler = (-axis).to_track_quat("-Z", "Y").to_euler()
            scene.render.filepath = str(out / (view + ".png"))
            bpy.ops.render.render(write_still=True)
        result["detail_views"] = {
            k: [list(c), list(a), l] for k, (c, a, l) in views.items()
        }
    (out / "measurements.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    render_color(scene, out, meta, result)
    status = "需返工" if issues else "通过"
    note = "、".join(issues) or geometry
    (out / "review.md").write_text(
        f"""# {name} · 空载装配

[资产说明](../../../../../Assets/Vehicles/Bikes/{name}/README.md) · [传动侧](Color/right.png) · [前斜](Color/front-right.png) · [装配检查原图](right.png) · [节点与尺寸](measurements.json)

Blender {bpy.app.version_string} 清空回读，米制，−Y 向前，−X 为骑手右。GLB SHA-256 `{result["sha256"]}`。{result["triangles"]:,} 三角形，{result["bytes"]:,} 字节。

检查项 | 状态 | 证据 / 实测 | 用途
---|---|---|---
空载回读与尺寸 | {status} | {note} | 静态尺度对照
原厂字形与隐藏结构 | 未验证 | 照片估计范围见资产说明 | 暂缓近看定版
动态联动和骑手配装 | 未验证 | 未做全行程与身高组合扫描 | 暂缓比赛
UE 分屏 | 未验证 | 未导入运行时 | 暂缓比赛
""",
        encoding="utf-8",
    )
    print("MEASURE", name, geometry, issues, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bikes", nargs="+")
    parser.add_argument("--batch", required=True)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    for name in args.bikes:
        review(name, args.batch, args.quick)
