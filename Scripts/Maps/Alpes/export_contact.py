"""Bake only the visible shoulder triangles, using the original GLB pivots (cm)."""
from pathlib import Path
import json
import math
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "Saved/Temp/AlpesCutbank"
DEST = ROOT / "Assets/Maps/Alpes/Terrain/Export/Cutbank.contact"
SUB = 9
STEP = 87.5 / SUB


def bake(directory, output):
    tiles = {}
    count = 0
    parts = json.loads((directory / "banks.json").read_text())
    for part in parts:
        ox, oy, oz = part["origin"]
        raw = (directory / (part["name"] + ".glb")).read_bytes()
        length, = struct.unpack_from("<I", raw, 12)
        doc = json.loads(raw[20:20 + length])
        prim = doc["meshes"][0]["primitives"][0]

        def values(index, fmt):
            a = doc["accessors"][index]
            view = doc["bufferViews"][a["bufferView"]]
            pos = 28 + length + view["byteOffset"]
            return struct.iter_unpack(fmt, memoryview(raw)[pos:pos + view["byteLength"]])

        nodes = []
        for x, z, y in values(prim["attributes"]["POSITION"], "<fff"):
            u, v = (705600 - ox - x*100)/STEP, (529200 - oy - y*100)/STEP
            if max(abs(u-round(u)), abs(v-round(v))) > .001 or not math.isfinite(z):
                raise ValueError("Incompatible shoulder lattice")
            nodes.append((round(u), round(v), z*100 + oz))
        total = 0
        for a, b, c in values(prim["indices"], "<III"):
            triangle = nodes[a], nodes[b], nodes[c]
            i = min(p[0] for p in triangle)
            j = min(p[1] for p in triangle)
            key = i//SUB, j//SUB
            if key not in tiles:
                tiles[key] = ([0.] * 100, bytearray(84))
            heights, masks = tiles[key]
            corners = 0
            for u, v, height in triangle:
                if u-i > 1 or v-j > 1:
                    raise ValueError("Bad triangle extent")
                corners |= 1 << (u-i + 2*(v-j))
                k = u-key[0]*SUB + 10*(v-key[1]*SUB)
                if heights[k] and abs(heights[k]-height) > .01:
                    raise ValueError("Inconsistent seam")
                heights[k] = height
            bit = {7: 1, 14: 2}[corners]
            cell = i%SUB + SUB*(j%SUB)
            if masks[cell] & bit:
                raise ValueError("Duplicate triangle")
            masks[cell] |= bit
            total += 1
        if total != part["triangles"]:
            raise ValueError("Triangle count mismatch")
        count += total

    # The source meshes were generated on this specific terrain. Do not silently
    # re-bind a stale contact layer when the underlying terrain changes.
    trail = (ROOT / "Saved/Maps/Alpes/Rush/Alpes.trails").read_bytes()
    parent, = struct.unpack_from("<I", trail, 20)
    if parent != 0xca272966 or zlib.crc32(trail[24:]) != parent:
        raise ValueError("Invalid trail")
    body = b"".join(struct.pack("<ii100f84s", *key, *h, m) for key, (h, m) in sorted(tiles.items()))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(struct.pack("<4sIII", b"RCL1", parent, len(tiles), zlib.crc32(body)) + body)
    print(len(parts), "parts", count, "triangles", len(tiles), "tiles", hex(parent), hex(zlib.crc32(body)))


if __name__ == "__main__":
    bake(Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE, DEST)
