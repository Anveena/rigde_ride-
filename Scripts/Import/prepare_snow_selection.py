"""Stage named GLB inputs for the UE snow display importer. Requires Pillow for WebP."""

import hashlib
import json
import struct
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "Saved/Temp/SnowSelection"


def chunk(data, tag, pad):
    data += pad * (-len(data) % 4)
    return struct.pack("<I4s", len(data), tag) + data


def prepare(source, name):
    raw = source.read_bytes()
    assert raw[:4] == b"glTF" and raw[16:20] == b"JSON"
    end = 20 + struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:end])
    assert raw[end + 4 : end + 8] == b"BIN\0" and len(doc["buffers"]) == 1
    binary = raw[end + 8 :]
    for i, mat in enumerate(doc["materials"]):
        mat["name"] = f"M_{name}_{i:02}_{mat['name']}"
    for i, image in enumerate(doc["images"]):
        image["name"] = f"T_{name}_{i:02}"
    if "EXT_texture_webp" in doc.get("extensionsUsed", []):
        from PIL import Image

        # Keep all original mesh/accessor offsets. Append lossless texture payloads.
        binary = bytearray(binary)
        for image in doc["images"]:
            if image["mimeType"] != "image/webp":
                continue
            view = doc["bufferViews"][image["bufferView"]]
            start = view.get("byteOffset", 0)
            img = Image.open(BytesIO(binary[start : start + view["byteLength"]]))
            buf = BytesIO()
            img.save(buf, "PNG", compress_level=1)
            buf.seek(0)
            assert img.tobytes() == Image.open(buf).tobytes()
            binary.extend(bytes(-len(binary) % 4))
            view.update(byteOffset=len(binary), byteLength=len(buf.getvalue()))
            binary.extend(buf.getvalue())
            image["mimeType"] = "image/png"
        for texture in doc["textures"]:
            if "EXT_texture_webp" in texture.get("extensions", {}):
                texture["source"] = texture["extensions"].pop("EXT_texture_webp")["source"]
                if not texture["extensions"]:
                    del texture["extensions"]
        for key in ("extensionsUsed", "extensionsRequired"):
            if "EXT_texture_webp" in doc.get(key, []):
                doc[key].remove("EXT_texture_webp")
                if not doc[key]:
                    del doc[key]
        doc["buffers"][0]["byteLength"] = len(binary)
    # A shared top/base atlas can be imported twice by Interchange. Give
    # its texture objects separate display names even if the pixels are shared.
    for i, tex in enumerate(doc["textures"]):
        tex["name"] = f"T_{name}_{i:02}"
    payload = chunk(json.dumps(doc, separators=(",", ":")).encode(), b"JSON", b" ") + chunk(
        bytes(binary), b"BIN\0", b"\0"
    )
    (STAGE / f"SM_{name}.glb").write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(payload)) + payload)
    return hashlib.sha256(raw).hexdigest()


if __name__ == "__main__":
    STAGE.mkdir(exist_ok=True, parents=True)
    sources = {}
    for kind, count in [("Snowboard", 14), ("Ski", 13)]:
        for number in range(1, count + 1):
            name = f"{kind}{number:02}"
            file = ROOT / "Assets/Vehicles" / (kind + "s") / name / "Export" / (name + ".glb")
            sources[name] = prepare(file, name)
    (STAGE / "sources.json").write_text(json.dumps(sources, indent=2), encoding="utf8")
