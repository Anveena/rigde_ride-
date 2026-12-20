"""Exercise isolated packages with reproducible, exact-size world payloads. Never modify the base."""
import argparse
from copy import deepcopy
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zlib import crc32

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_baseline import ROOT, check_build, digest, read_table, require, wire, write_table
from perf_windows import Monitor

pb, encode = wire.pb, wire.serialize
LAB = "CollisionLab"
LIMITS = dict(definitions=1024, bindings=16384, faces=100000, directory=16 << 20,
              coordinate=2000000, vertices=300000, visuals=16 << 20,
              block=1 << 20, instances=1000000, stream=192 << 20)
OLD = dict(definitions="total", bindings="visuals.pb", faces="indices", directory="objects.pb file",
           coordinate="position_cm", vertices="indices", visuals="visuals.pb",
           block="length", instances="total", stream="block 0 file")
INVALID = dict(total="total", overflow="offset", index="indices", outOfRange="position_cm",
               duplicate="definition_id")
IDENTITY = dict(forgedId="stable_id", forgedPart="stable_id", repeatedPart="part_id",
                unknownVersion="identity_version")
NUMERIC, LETTERS = "numeric", "letters"


def cases(legacy):
    for axis, limit in LIMITS.items():
        for delta in (-1, 0, 1):
            # The old position bound alone was exclusive.
            mark = OLD[axis] if (legacy or axis == "block") and (delta > 0 or (axis == "coordinate" and delta == 0)) else ""
            yield axis, limit + delta, mark
    for case in ("fraction", "edge"):
        yield case, 0, "position_cm" if legacy else ""
    yield "transform", 0, "position_cm"
    for case, mark in INVALID.items():
        yield case, 0, mark
    if not legacy:
        for case, mark in IDENTITY.items():
            yield case, 0, mark
        yield "budget", 0, "budget"
        yield NUMERIC, 1000000, ""
        yield LETTERS, 1000000, ""


def stable(name):
    # Independent of the production compiler, also acts as the legacy oracle.
    value = 14695981039346656037
    for byte in name.lower().encode("ascii"):
        value = ((value ^ byte) * 1099511628211) & 0xffffffffffffffff
    return value


def alpha(i):
    # Bijective over [0, 26**5). Digits and FName numeric-suffix sharing are impossible.
    return "".join(chr(97 + (i // d) % 26) for d in (456976, 17576, 676, 26, 1))


def strip(definition, count):
    part = definition.parts.add(role="solid", material_id="Granite")
    g = part.geometry
    g.xyz_cm.extend(v for i in range(count + 2) for v in (i // 2, i % 2, 0))
    g.indices.extend(k for i in range(count) for k in (i, i + 1 + i % 2, i + 2 - i % 2))
    return part


def directory_geometry(directory, target):
    # A 16 MiB directory comprised of six *referenced* meshes. Adjust the last
    # strip's length and the first instance name. No unknown fields or padding bytes.
    for i in range(5):
        strip(directory.definitions.add(id=f"Road{i}"), 99000)
    tail = directory.definitions.add(id="Road5")
    lo, hi = 1, 100000
    while lo < hi:
        mid = (lo + hi + 1) // 2
        tail.ClearField("parts")
        strip(tail, mid)
        if directory.ByteSize() <= target - 360:
            lo = mid
        else:
            hi = mid - 1
    tail.ClearField("parts")
    strip(tail, lo)
    return 5*99000 + lo


def wide_ids(n, key, target):
    # All item lengths use a two-byte varint; only ordinal sizes vary by block.
    overhead = sum(pb.InstanceChunk(major=1, ordinal=i).ByteSize() for i in range((n+255)//256))
    item = pb.InstanceChunk()
    item.items.add(id="A"*80, definition_id=key, position_cm=(0, 0, 0), yaw_deg=0)
    width, more = divmod(target - overhead, n)
    width += 80 - item.ByteSize()
    require(12 <= width <= 95, "stream id width")
    return lambda i: ("W" * (width + (i < more) - 7)) + f"{i:07}"


def chunks(directory, count, name, position, mode):
    data = bytearray()
    directory.total = count
    keys = [d.id for d in directory.definitions]
    for start in range(0, count, 256):
        block = pb.InstanceChunk(major=1, ordinal=start//256)
        for i in range(start, min(start+256, count)):
            item = block.items.add(id=name(i), definition_id=keys[i % len(keys)],
                                   position_cm=position(i), yaw_deg=0)
            if mode in IDENTITY or mode in (NUMERIC, LETTERS):
                item.stable_id = stable(item.id)
                if i == 1 and mode == "forgedId":
                    item.stable_id = stable(name(0))
        payload = encode(block)
        require(len(payload) <= 1 << 20, "oversized block")
        directory.blocks.add(offset=len(data), length=len(payload), count=len(block.items), crc32=crc32(payload))
        data.extend(payload)
    if count <= 256:
        directory.inline_block = bytes(data)
    return data



def vertex_boundary(part, count):
    # At 300001 vertices the extra point coincides with the existing end of the
    # mesh. This isolates the vertex-array check from the 100000-triangle check.
    g = part.geometry
    g.Clear()
    for i in range(100000):
        x, y = 2*(i % 400), 2*(i // 400)
        g.xyz_cm.extend((x, y, 0, x+1, y, 0, x, y+1, 0))
    g.indices.extend(range(300000))
    if count < 300000:
        g.indices[-1] = 299996
        del g.xyz_cm[-3:]
    if count > 300000:
        g.xyz_cm.extend(g.xyz_cm[-3:])
    require(len(g.xyz_cm) == 3*count, "vertex count")


def visual_geometry(directory, views, target):
    # One authored panel per definition. Exactly target bytes without unknown fields.
    def panel(n, i):
        binding = views.bindings.add(definition_id=f"Wall{i}", color=[1, .5, .125])
        binding.panel.CopyFrom(strip(pb.Definition(), n).geometry)

    for i in range(5):
        panel(99000, i)
    lo, hi = 1, 100000
    while lo < hi:
        mid = (lo+hi+1)//2
        panel(mid, 5)
        if views.ByteSize() <= target:
            lo = mid
        else:
            hi = mid-1
        views.bindings.pop()
    panel(lo, 5)
    views.bindings[-1].definition_id += "A"*(target - views.ByteSize())
    require(views.ByteSize() == target, "visual bytes")
    for binding in views.bindings:
        strip(directory.definitions.add(id=binding.definition_id), 1)


def size_block(directory, target):
    # Forward-compatible opaque protobuf field 15, length-delimited. A normal
    # 256-record chunk of legal IDs is much smaller than the decoder's hard limit.
    size = target - len(directory.inline_block) - 4
    require(16384 <= size < (1 << 21), "padding length")
    directory.inline_block += bytes((0x7a, 128 | (size & 127), 128 | ((size >> 7) & 127),
                                     size >> 14)) + bytes(size)
    directory.blocks[0].length = target
    directory.blocks[0].crc32 = crc32(directory.inline_block)
    require(len(directory.inline_block) == target, "block length")

def fixture(mode, value, mesh):
    """Return authored streams and exact native expectations. Reusable by G18/G19/G21."""
    directory = pb.ObjectDirectory(major=1, scene_id=LAB, units="cm_deg")
    views = pb.VisualBindings(major=1, scene_id=LAB)
    identity = mode in IDENTITY or mode in (NUMERIC, LETTERS)
    if identity:
        directory.identity_version = 2 if mode == "unknownVersion" else 1
    count = {"definitions": value, "instances": value, "stream": 900000, "budget": 200000,
             NUMERIC: value, LETTERS: value, "directory": 6}.get(mode, 2)
    key = "Structure".ljust(96, "K") if mode == "stream" else "Structure"
    if mode == "directory":
        faces = directory_geometry(directory, value)
    elif mode == "visuals":
        visual_geometry(directory, views, value)
        count = faces = len(views.bindings)
    else:
        triangles = value if mode == "faces" else 100001 if mode == "budget" else 1
        faces = triangles * count
        for i in range(count if mode == "definitions" else 1):
            d = directory.definitions.add(id=f"Arch{i}" if mode == "definitions" else key)
            p = strip(d, triangles)
            if mode == "vertices":
                vertex_boundary(p, value)
                faces = 100000*count
            if identity:
                p.part_id = "Deck"
                p.stable_id = stable(p.part_id) ^ int(mode == "forgedPart")
            if mode == "repeatedPart":
                d.parts.append(p)
            if mode == "index":
                p.geometry.indices[-1] = 0xffffffff
    if mode == "bindings":
        # One instanced model, varied legal sizes. This exercises actual placement
        # and does not allocate a separate procedural actor for every binding.
        count, faces = 1, 1
        for i in range(value):
            views.bindings.add(definition_id=key, mesh=mesh, size_cm=(10 + i/1000, 10, 10))
    def name(i):
        return "Post_" + str(0 if mode == "duplicate" else i)
    if mode == LETTERS:
        name = alpha
    if mode == "stream":
        name = wide_ids(count, key, value)

    def position(i):
        if mode == "coordinate":
            return (-value if i == 0 else value, 0, 0)
        if mode == "edge":
            return (-4000000 if i == 0 else 3999999, 0, 0)
        if mode == "fraction":
            return (-2987654.1234564 if i == 0 else 2987654.1234568, 0, 0)
        if mode == "transform":
            return (4000000, 0, 0)
        if mode == "outOfRange":
            return (4000000.01, 0, 0)
        return (50000 + (i % 1000)*20, (i // 1000)*20, 0)

    data = chunks(directory, count, name, position, mode)
    if mode == "directory":
        pad = value - directory.ByteSize()
        require(0 <= pad <= 80, f"directory id adjustment {pad}")
        def name(i):
            return ("A"*pad if not i else "") + f"Post_{i}"
        directory.ClearField("blocks")
        data = chunks(directory, count, name, position, mode)
        require(directory.ByteSize() == value, "directory bytes")
    if mode == "stream":
        require(len(data) == value, "stream bytes")
    if mode == "block":
        size_block(directory, value)
    if mode == "total":
        directory.total = 0xffffffff
    if mode == "overflow":
        directory.blocks[0].offset = 0xffffffffffffffff
    files = {"objects": encode(directory)}
    if count > 256:
        files["instances"] = data
    if views.bindings:
        files["visuals"] = encode(views)
    min_x = round(position(0)[0], 6)
    right = [max(d.parts[0].geometry.xyz_cm[::3]) for d in directory.definitions]
    max_x = round(max(position(i)[0] + right[i % len(right)] for i in range(min(count, 1000))), 6)
    expected = dict(instances=count, definitions=len(directory.definitions), bindings=len(views.bindings),
                    bodies=count, firstId=stable(name(0)), lastId=stable(name(count-1)),
                    faces=faces, minX=min_x, maxX=max_x)
    return files, expected


def install(folder, original, files):
    # Preserve every unrelated manifest member byte for byte. Even bad blocks have
    # valid outer checksums, so each rejection reaches the intended inner validator.
    manifest = deepcopy(original)
    scene = next(s for s in manifest.scenes if s.id == LAB)
    for field, suffix in wire.STREAMS.items():
        filename = LAB + "." + suffix
        if scene.HasField(field):
            scene.ClearField(field)
            manifest.files.remove(next(f for f in manifest.files if f.name == filename))
        path = folder / filename
        if field not in files:
            path.unlink(missing_ok=True)
            continue
        blob = files[field]
        path.write_bytes(blob)
        setattr(scene, field, filename)
        manifest.files.add(name=filename, kind=field, major=1, length=len(blob), crc32=crc32(blob))
    (folder / wire.CATALOG).write_bytes(wire.wrap(manifest))


def launch(trial, dest, marker, expected, legacy, *, visual_count=None):
    dest.mkdir()
    args = [str(trial/"RidgeRide.exe"), "--scene", LAB, "--quick_start", "1", "-nullrhi",
            "-nosound", "-unattended", "-forcelogflush", "-LogCmds=LogRideBaseline Verbose",
            f"-abslog={dest/'game.log'}", f"-UserDir={dest}"]
    if marker:
        args.append("-seconds=4")
    else:
        # Exit through EndPlay so the packaged baseline writes load, block and native audits.
        args += ["-ExecCmds=Automation Now;RunTests RidgeRide.Launch.CurrentScene", "-seconds=2"]
    (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    monitor = Monitor(dest)
    proc = monitor(args, cwd=trial, timeout=240, creationflags=subprocess.CREATE_NO_WINDOW)
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(not re.search(r"Fatal error:|Ensure condition failed|Result=\{Fail", log), str(dest))
    stats = dict(code=proc.returncode, rejection="", names="", nameBytes="", mapBytes="",
                 peakBytes="", runPeak="", ready_ms="", native="")
    if marker:
        error = re.search(r"LogTemp: Error: RidgeLaunch: (.+)", log)
        require(proc.returncode in (0, 2) and "RequestExitWithStatus(0, 2," in log and
                "RidgeReady" not in log and error and LAB in error[1] and marker in error[1],
                f"{dest} expected rejection {marker}")
        stats["rejection"] = error[1]
        return stats
    require(proc.returncode == 0 and "Result={Success} Name={CurrentScene}" in log and
            "RidgeReady scene=CollisionLab" in log and "LogTemp: Error:" not in log, str(dest))
    raw = dest/"Saved/Reports/Tests/WorldData"
    load, = read_table(raw/"load.csv")
    records = read_table(raw/"blocks.csv")
    n = expected["instances"]
    require([int(r["ordinal"]) for r in records] == list(range((n+255)//256)) and
            sum(int(r["count"]) for r in records) == n, f"{dest} block counts")
    placed = expected["bindings"] if visual_count is None else visual_count
    require(int(load["visuals"]) == placed, f"{dest} placed visuals")
    native = raw/("scale-native.csv" if max(n, placed) > 10000 else "native.txt")
    stats.update(runPeak=load["peak_bytes"], ready_ms=load["ready_ms"], native=digest(native.read_bytes()))
    if not legacy:
        line = re.search(r"WorldCapacity instances=.+", log)
        require(line, f"{dest} missing WorldCapacity")
        measured = dict(re.findall(r"(\w+)=([0-9.-]+)", line[0]))
        for key, value in expected.items():
            actual = float(measured[key]) if key in ("minX", "maxX") else int(measured[key])
            require(actual == value, f"{dest} {key} expected {value}, got {actual}")
        for key in ("names", "nameBytes", "mapBytes", "peakBytes"):
            stats[key] = int(measured[key])
        require(stats["mapBytes"] > 0 and stats["peakBytes"] > 0, f"{dest} no map or peak")
        if n >= 900000:
            require(stats["names"] == stats["nameBytes"] == 0, f"{dest} pooled instance names")
    return stats


def exercise(package, report, legacy, subset):
    report.mkdir(parents=True)
    before = check_build(package, report, "before")
    maps = package/"RidgeRide/Maps"
    wire.read_catalog(maps, True)
    original = wire.unpack((maps/wire.CATALOG).read_bytes())
    bindings = pb.VisualBindings.FromString((maps/(LAB+".visuals.pb")).read_bytes())
    mesh = next(b.mesh for b in bindings.bindings if b.mesh)
    rows, inventory, failures = [], [], []
    scratch = ROOT/"Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp:
        trial = Path(tmp)/"Package"
        shutil.copytree(package, trial, ignore=shutil.ignore_patterns("Profile", "Saved"))
        for mode, value, marker in cases(legacy):
            if subset and mode not in subset:
                continue
            case = f"{mode}-{value}" if value else mode
            print("prepare", case, flush=True)
            files, expected = fixture(mode, value, mesh)
            stage = trial/"RidgeRide/Maps"
            install(stage, original, files)
            for field, blob in files.items():
                inventory.append(dict(case=case, file=LAB+"."+wire.STREAMS[field],
                                      bytes=len(blob), sha256=digest(blob)))
            write_table(report/"fixtures.csv", inventory)
            try:
                result = launch(trial, report/case, marker, expected, legacy)
            except (AssertionError, ValueError, OSError, KeyError, subprocess.TimeoutExpired) as exc:
                failures.append(dict(case=case, reason=str(exc)))
                write_table(report/"failures.csv", failures)
                print("FAIL", case, exc, flush=True)
                continue
            rows.append(dict(case=case, **expected, **result))
            write_table(report/"results.csv", rows)
            print("PASS", case, result["rejection"], flush=True)
    require(before == check_build(package, report, "after"), "package modified")
    require(not failures and rows, f"failed or empty suite {failures}")
    print("PASS", before["Version"], len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--legacy", action="store_true", help="check the pre-migration reader")
    parser.add_argument("--only", nargs="+", choices=sorted({c[0] for c in cases(False)}))
    args = parser.parse_args()
    exercise(args.package.resolve(), args.report.resolve(), args.legacy, args.only)

