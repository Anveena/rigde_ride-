"""Inventory GLB/glTF metadata without importing assets or fetching dependencies."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys


def read_model(path):
    raw = path.read_bytes()
    if path.suffix.lower() == ".glb":
        magic, version, size, length, tag = struct.unpack_from("<4sIII4s", raw)
        if (magic, version, size, tag) != (b"glTF", 2, len(raw), b"JSON") or length > len(raw)-20:
            raise ValueError("invalid GLB 2 header or JSON length")
        data = raw[20:20 + length]
    elif path.suffix.lower() == ".gltf":
        data = raw
    else:
        raise ValueError("expected .glb or .gltf")
    model = json.loads(data)
    if model["asset"]["version"] != "2.0":
        raise ValueError("expected glTF 2.0")
    return model, hashlib.sha256(raw).hexdigest()


def inspect(path):
    model, digest = read_model(path)
    nodes = model.get("nodes", [])
    parents = {}
    for index, node in enumerate(nodes):
        for child in node.get("children", []):
            if child in parents or not 0 <= child < len(nodes):
                raise ValueError("invalid or ambiguous node parent")
            parents[child] = index
    skins = model.get("skins", [])
    result = {
        "source": str(path), "sha256": digest,
        "scope": "metadata only; translations are node-local, not fitted contacts or measured reach",
        "external_resources": [item["uri"] for group in ("buffers", "images")
                               for item in model.get(group, [])
                               if "uri" in item and not item["uri"].startswith("data:")],
        "meshes": len(model.get("meshes", [])),
        "skin_joints": [s["joints"] for s in skins],
        "animations": [{"name": a.get("name"), "channels": len(a["channels"])}
                       for a in model.get("animations", [])],
        "nodes": [],
    }
    for i, node in enumerate(nodes):
        pos = node["matrix"][12:15] if "matrix" in node else node.get("translation", [0, 0, 0])
        if len(pos) != 3 or not all(math.isfinite(x) for x in pos):
            raise ValueError("invalid node translation")
        result["nodes"].append({
            "id": i, "name": node.get("name"), "parent": parents.get(i),
            "mesh": node.get("mesh"), "skin": node.get("skin"),
            "translation_local_cm": [round(100*x, 5) for x in pos],
            "transform": {k: node[k] for k in ("rotation", "scale", "matrix") if k in node},
        })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        print(json.dumps([inspect(path) for path in args.assets], indent=2, allow_nan=False))
    except (OSError, TypeError, ValueError, KeyError, AttributeError, struct.error) as error:
        print(f"Cannot inventory asset: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
