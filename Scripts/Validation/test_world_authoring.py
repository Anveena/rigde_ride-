"""Combined stress through the production JSON compiler, disk staging, verifier and packaged reader."""
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_capacity import LAB, ROOT, alpha, check_build, launch, require, stable, wire, write_table
from test_world_baseline import world_objects, file_digest

COUNT = 1_000_001
KEYS = 16_385


def label(index):
    return "Placement".ljust(80, "x") + alpha(index)


def key(index):
    return "Structure".ljust(80, "y") + alpha(index)


def author(work):
    library = work/"Assets/WorldObjects/Definitions.json"
    library.parent.mkdir(parents=True)
    with library.open("w", encoding="ascii") as out:
        out.write("{")
        for i in range(KEYS):
            parts = [dict(id="Pillar"+alpha(4*i+j), shape="trunk", material="Wood",
                          role="solid", offsetM=[0,j,0]) for j in range(4 if i else 1)]
            if i:
                out.write(",\n")
            out.write(json.dumps(key(i))+":"+json.dumps(dict(visual="meadow",parts=parts)))
        out.write("}")
    with (work/"Objects.json").open("w", encoding="ascii") as out:
        out.write("[")
        for i in range(COUNT):
            y, x = divmod(i, 1001)
            item = dict(id=label(i), object=key(i if i < KEYS else 0),
                        positionM=[(x-500)*50,(y-500)*50+10,0], yaw=0)
            if i:
                out.write(",\n")
            out.write(json.dumps(item, separators=(",",":")))
        out.write("]")


def exercise(package, report):
    report.mkdir(parents=True)
    before = check_build(package, report, "before")
    with TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as tmp:
        work = Path(tmp)
        trial = Path(shutil.copytree(package, work/"Probe", ignore=shutil.ignore_patterns("Profile","Saved")))
        maps = trial/"RidgeRide/Maps"
        catalog = wire.read_catalog(maps, True)
        entry = next(s for s in catalog["scenes"] if s["id"]==LAB)
        for field in wire.STREAMS:
            if field in entry:
                old = entry.pop(field)
                catalog["files"].remove(old)
                (maps/old).unlink()
        author(work)
        print("JSON ready", flush=True)
        data = world_objects.profiles()
        world_objects.compile_objects(work, "Objects.json", data, work, compact=True)
        require(len(data["bodies"]) == 1+4*(KEYS-1) and len(data["visuals"]) == KEYS, "template expansion")
        files = wire.object_files(entry, data, work, output=maps)
        del data
        catalog["files"].extend(files)
        (maps/wire.CATALOG).write_bytes(wire.catalog_bytes(maps, catalog))
        sizes = {key: (maps/entry[key]).stat().st_size for key in wire.STREAMS}
        require(sizes["objects"] > 16 << 20 and sizes["instances"] > 192 << 20, str(sizes))
        print("Compiled", sizes, flush=True)
        inventory = []
        for path in (work/"Objects.json",work/"Assets/WorldObjects/Definitions.json",*files.values(),maps/wire.CATALOG):
            with path.open("rb") as stream:
                inventory.append(dict(file=path.name, bytes=path.stat().st_size,
                                      sha256=file_digest(stream,"sha256").hexdigest()))
        write_table(report/"fixtures.csv", inventory)
        require(wire.read_catalog(maps, True) == catalog, "round trip")
        print("Verified", flush=True)
        expected = dict(instances=COUNT, definitions=KEYS, bindings=KEYS, bodies=COUNT+3*(KEYS-1),
                        firstId=stable(label(0)), lastId=stable(label(COUNT-1)),
                        faces=12*(COUNT+3*(KEYS-1)), minX=-2500023, maxX=2500023)
        result = launch(trial, report/"Game", "", expected, False, visual_count=COUNT)
        write_table(report/"results.csv", [dict(**expected, **result)])
    require(before == check_build(package, report, "after"), "Base changed")
    print("PASS", before["Version"], expected, result)


if __name__ == "__main__":
    exercise(*(Path(x).resolve() for x in sys.argv[1:]))
