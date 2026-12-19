"""Check the editor plan and compare decoded field batches after a library move."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from struct import unpack
import sys
from zlib import crc32, decompress

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Scripts/Build"))
from environment import read_catalog, read_json, resolve, require
import world_messages as wire
from verify_maps import verify_field, verify_pair


def fingerprint(file, relocate):
    # Compare all bytes except the exact package paths that were deliberately migrated.
    batches = Counter()
    counts = Counter()
    with file.open("rb") as stream:
        header = stream.read(12)
        kind = 0
        while True:
            raw, size, crc = unpack("<III", stream.read(12))
            block = stream.read(size)
            if size != raw:
                block = decompress(block)
            require(len(block) == raw and crc32(block) == crc, f"Invalid block {file}")
            keys = []
            offset = 0
            for _ in range((0, 1, 3)[kind]):
                n, = unpack("<i", block[offset:offset+4])
                require(0 <= n < 1024, "Expected ANSI path")
                text = block[offset+4:offset+4+n].rstrip(b"\0").decode("ascii")
                if relocate and "/Field/Traverse/" not in text:
                    text = text.replace("/Game/RidgeRide/Maps/Alpes/", "/Game/RidgeRide/Environment/")
                keys.append(text)
                offset += 4+n
            if kind == 2 and keys[-1]:
                counts[keys[-1]] += unpack("<i", block[offset:offset+4])[0]
            batches[(kind, tuple(keys), sha256(memoryview(block)[offset:]).hexdigest())] += 1
            kind = stream.read(1)[0]
            if not kind:
                require(not stream.read(1), "Trailing data")
                break
    return header, batches, counts


def check_plan(entry, count):
    plan = read_json(ROOT / entry["environment"])
    library = entry["library"]
    base = resolve(plan, count, library)
    for title, change in [
        ("unknown climate", dict(climate="other")),
        ("missing winter appearance", dict(season="winter")),
        ("missing community", dict(communities=["scree"])),
        ("bad route", dict(lifts=[count])),
        ("wrong category", dict(bindings={"fern": "N02"})),
        ("collision replacement", dict(bindings={"spruce": "N01"})),
    ]:
        try:
            resolve(dict(plan, **change), count, library)
        except ValueError:
            print("PASS rejected", title)
        else:
            raise ValueError(f"Unexpected acceptance of {title}")
    alternate = resolve(dict(plan, bindings={"fern": "N13"}), count, library)
    for key, value in base["slots"].items():
        changed = alternate["slots"][key]
        if value["id"] == "G04":
            require(changed["id"] == "N13", "Wrong role replacement")
        else:
            require(changed == value, f"Unexpected change to {key}")
    print("PASS alternate fern binding", len(base["slots"]), "slots")


def main(baseline, current):
    read_catalog()
    source = read_json(ROOT / "Config/RidgeScenes.json")
    entries = {e["id"]: e for e in source["scenes"]}
    for scene in wire.read_catalog(current,True)["scenes"]:
        if "field" not in scene:
            continue
        name = scene["id"]
        path = current / scene["field"]
        verify_field(path, verify_pair(current, scene))
        if "environment" in entries[name]:
            with (current / (name+".bin")).open("rb") as f:
                _, count = unpack("<4sI", f.read(8))
            check_plan(entries[name], count)
        old = fingerprint(baseline / scene["field"], True)
        new = fingerprint(path, False)
        require(old[0] == new[0], "Changed field header")
        if old[1] != new[1]:
            raise ValueError(f"Changed batches: {(old[1]-new[1]).most_common(3)} / {(new[1]-old[1]).most_common(3)}")
        require(new[2] == old[2], "Instance count mismatch")
        print("PASS", name, "contact and geometry payloads", sum(new[1].values()), "blocks",
              len(new[2]), "model IDs", sum(new[2].values()), "named instances")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
