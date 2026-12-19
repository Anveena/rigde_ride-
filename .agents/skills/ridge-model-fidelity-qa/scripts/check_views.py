"""Check one Render-ModelReview.py batch. No judgement of visual quality."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

QUICK = {
    "rider": "front right rear front-left",
    "bike": "left right front-right rear-left",
    "snow": "top base left nose-right",
}
ORBIT = "front front-left left rear-left rear rear-right right front-right"
SNOW = "top base left right nose tail nose-left nose-right tail-left tail-right"


def png_size(path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid PNG signature")
    i, size, pixels = 8, None, 0
    while i + 12 <= len(data):
        n, tag = struct.unpack_from(">I4s", data, i)
        end = i + 8 + n
        if end+4 > len(data) or zlib.crc32(data[i+4:end]) != struct.unpack_from(">I", data, end)[0]:
            raise ValueError("truncated PNG or bad chunk CRC")
        if i == 8:
            if tag != b"IHDR" or n != 13:
                raise ValueError("missing IHDR")
            size = list(struct.unpack_from(">II", data, i+8))
        if tag == b"IDAT":
            pixels += n
        if tag == b"IEND" and n == 0 and pixels:
            return size
        i = end+4
    raise ValueError("missing image data or end")


def check(asset, batch, preset, coverage):
    manifest = json.loads((batch / "render.json").read_text(encoding="utf-8-sig"))
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()
    expected = QUICK[preset] if coverage == "quick" else SNOW if preset == "snow" else ORBIT
    issues = []
    if not manifest.get("source_sha256"):
        issues.append("missing source hash; verify batch provenance separately")
    elif manifest["source_sha256"] != digest:
        issues.append("asset hash differs from batch")
    if manifest.get("preset") != preset:
        issues.append("preset mismatch")
    if manifest.get("dimensions_px") != [3840, 2160]:
        issues.append("manifest size is not 3840 x 2160")
    cameras = manifest.get("camera_directions", {})
    if not isinstance(cameras, dict):
        raise ValueError("invalid camera_directions")
    for view in expected.split():
        if view not in cameras:
            issues.append(f"{view}: not recorded in manifest")
        try:
            if png_size(batch / (view + ".png")) != [3840, 2160]:
                issues.append(f"{view}: wrong PNG size")
        except (ValueError, OSError) as error:
            issues.append(f"{view}: {error}")
    return {"source_sha256": digest, "coverage": coverage, "expected_views": expected.split(),
            "scope": "primary file hash and standard 4K PNG containers only", "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("asset", type=Path)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--preset", choices=QUICK, required=True)
    parser.add_argument("--coverage", choices=("quick", "full"), required=True)
    args = parser.parse_args()
    try:
        report = check(args.asset, args.batch, args.preset, args.coverage)
    except (ValueError, OSError, AttributeError, TypeError) as error:
        print(f"Cannot check batch: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    sys.exit(main())
