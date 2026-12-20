"""P00-G18 isolated CollisionLab worlds for same-process name-pool and failure tests."""
from pathlib import Path
from zlib import crc32

import test_world_capacity as capacity
from test_world_baseline import digest, require, wire

LAB = capacity.LAB
MILLION = 1_000_000
FRESH = 1024


def _fresh(index):
    # Continue the bijective all-letter sequence after the G15 million. No suffix
    # can be folded into an FName number. Keep the definition and geometry fixed.
    directory = wire.pb.ObjectDirectory(major=1, scene_id=LAB, units="cm_deg", identity_version=1)
    part = capacity.strip(directory.definitions.add(id="Structure"), 1)
    part.part_id = "Deck"
    part.stable_id = capacity.stable(part.part_id)

    def name(i):
        return capacity.alpha(MILLION + index * FRESH + i)

    def position(i):
        return (50000 + (i % 1000)*20, (i // 1000)*20, 0)

    data = capacity.chunks(directory, FRESH, name, position, capacity.LETTERS)
    return {"objects": wire.serialize(directory), "instances": data}, dict(
        instances=FRESH, firstId=capacity.stable(name(0)), lastId=capacity.stable(name(FRESH-1)))


def prepare(package: Path, root: Path):
    """Create a new fixture root and return one inventory row per isolated directory."""
    maps = package / "RidgeRide/Maps"
    source = wire.unpack((maps / wire.CATALOG).read_bytes())
    scene = next(s for s in source.scenes if s.id == LAB)
    require(scene.mode == "free" and scene.level == "/Engine/Maps/Entry" and
            not scene.HasField("field"), "Unexpected CollisionLab dependency")
    # A complete, single-scene catalog. Never copy Alpes or StylePark payloads.
    catalog = wire.pb.Catalog(major=1, default_scene=LAB)
    catalog.scenes.append(scene)
    for record in source.files:
        if record.name == wire.PHYSICS or record.name.startswith(LAB + "."):
            catalog.files.append(record)
    # These G15 fixtures replace the selected scene with eager object streams,
    # including when the two control visits use the G22 partition package.
    isolated = catalog.scenes[0]
    for field in ("partition", "pages"):
        if isolated.HasField(field):
            name = getattr(isolated, field)
            catalog.files.remove(next(f for f in catalog.files if f.name == name))
            isolated.ClearField(field)
    physics = (maps / wire.PHYSICS).read_bytes()
    expected = next(f for f in catalog.files if f.name == wire.PHYSICS)
    require((len(physics), crc32(physics)) == (expected.length, expected.crc32), "Physics.pb mismatch")
    root.mkdir(parents=True)
    rows = []

    def emit(case, files, stats):
        dest = root / case
        dest.mkdir()
        (dest / wire.PHYSICS).write_bytes(physics)
        if case == "corrupt":
            # Preserve both manifest CRCs. Fail on the final inner block, after
            # three successful blocks have already allocated instance mappings.
            files["instances"][-1] ^= 1
        capacity.install(dest, catalog, files)
        if case == "missing":
            (dest / (LAB + ".instances.pb")).unlink()
        rows.append(dict(case=case, instances=stats["instances"], firstId=stats["firstId"],
                         lastId=stats["lastId"], catalog_sha=digest((dest / wire.CATALOG).read_bytes()),
                         stream_sha="" if case == "missing" else digest(files["instances"])))

    for mode in (capacity.NUMERIC, capacity.LETTERS):
        emit(mode, *capacity.fixture(mode, MILLION, ""))
    for i in range(22):
        emit(f"fresh{i+1:02}", *_fresh(i))
    emit("missing", *_fresh(22))
    emit("corrupt", *_fresh(23))
    # Commit a valid terrain and contact layer. Only the final visual block
    # terminator is corrupt, forcing rollback after the engine changed levels.
    park = root / "field"
    park.mkdir()
    damaged = wire.pb.Catalog(major=1, default_scene="StylePark")
    damaged.scenes.append(next(s for s in source.scenes if s.id == "StylePark"))
    for record in source.files:
        if record.name == wire.PHYSICS or record.name.startswith("StylePark."):
            data = (maps / record.name).read_bytes()
            require((len(data), crc32(data)) == (record.length, record.crc32), record.name)
            if record.name == "StylePark.field":
                data = data[:-1]
            (park / record.name).write_bytes(data)
            item = damaged.files.add()
            item.CopyFrom(record)
            item.length, item.crc32 = len(data), crc32(data)
    body = wire.serialize(damaged)
    envelope = wire.serialize(wire.pb.SceneManifest(catalog=body, crc32=crc32(body)))
    (park / wire.CATALOG).write_bytes(envelope)
    rows.append(dict(case="field", instances=0, firstId="", lastId="", catalog_sha=digest(envelope),
                     stream_sha=digest((park / "StylePark.field").read_bytes())))
    return rows
