"""Measure the baked V10 linkage and tyre clearance after a clean GLB import."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree


def tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ v.co for v in obj.data.vertices],
        [p.vertices[:] for p in obj.data.polygons],
    )


def check(path, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    scene = bpy.context.scene
    objects = scene.objects

    def at(key):
        return objects[key].matrix_world.translation

    def gap(a, b):
        return round((at(a) - at(b)).length * 1000, 5)

    traces = []
    tyres = [o for o in objects["RearAxle"].children if "Tread rubber" in o.name]
    assert len(tyres) == 1
    stationary = [
        o
        for o in objects
        if o.type == "MESH"
        and o.parent
        and (o.parent.name == "SeatpostAxis" or "Frame enamel" in o.name)
    ]
    fixed = [(o.name, tree(o)) for o in stationary]
    collisions = {}
    for frame in range(1, 50):
        scene.frame_set(frame)
        wheel = tree(tyres[0])
        for name, geometry in fixed:
            if wheel.overlap(geometry):
                collisions.setdefault(name, []).append(frame)
        traces.append(
            {
                "frame": frame,
                "upper_error_mm": gap("UpperBearing", "UpperJournal"),
                "lower_error_mm": gap("LowerBearing", "RearTriangle"),
                "spring_error_mm": gap("ShaftStart", "SpringEnd"),
                "eye_mm": gap("ShockMount_A", "ShockMount_B"),
                "rear_z_mm": round(1000 * at("RearAxle").z, 5),
                "rear_forward_mm": round(-1000 * at("RearAxle").y, 5),
            }
        )
    errors = max(row[key] for row in traces for key in row if "error" in key)
    lift = traces[24]["rear_z_mm"] - traces[0]["rear_z_mm"]
    result = {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "images": {im.name: list(im.size) for im in bpy.data.images},
        "tested": [k for k, _ in fixed],
        "overlaps": collisions,
        "max_error_mm": errors,
        "lift_mm": lift,
        "trace": traces,
    }
    out.write_text(json.dumps(result, indent=2))
    print("V10 check", errors, lift, traces[24], collisions, result["images"])
    if errors > 0.01 or abs(lift - 208) > 0.05 or collisions:
        raise ValueError("V10 motion check failed")


if __name__ == "__main__":
    check(*(Path(arg).resolve() for arg in sys.argv[sys.argv.index("--") + 1 :]))
