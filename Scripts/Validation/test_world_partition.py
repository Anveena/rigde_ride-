"""G19. Freeze the eager reader before evaluating the isolated spatial build."""
from pathlib import Path
from copy import deepcopy
import msvcrt
import re
import subprocess
from zlib import crc32
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_capacity as capacity
from test_world_baseline import ROOT, check_build, digest, read_table, require, wire, write_table
import partition_fixture as fixture

from World import partition_probe_pb2 as probe
from perf_windows import Monitor
from world_partition import compile_partition, verify_partition
import test_plain_profile as plain
import test_runtime_messages as runtime
import test_partition_cost as costs

pb = wire.pb
LAB = capacity.LAB


def audit_eager(output):
    src = pb.PartitionSource.FromString((output/"reference.pb").read_bytes())
    shapes = {s.id:s for s in src.shapes}
    expected = {(p.stable_id, shapes[p.definition_id].part.stable_id): p for p in src.items}
    cap = pb.ObjectDirectory.FromString((output/(LAB+".objects.pb")).read_bytes())
    definitions = {d.id:d for d in cap.definitions}
    maximum, samples = 0., 0
    with (output/(LAB+".instances.pb")).open("rb") as stream:
        for block in cap.blocks:
            require(stream.tell()==block.offset,"eager read offset")
            raw = stream.read(block.length)
            require(crc32(raw)==block.crc32,"eager read CRC")
            for item in pb.InstanceChunk.FromString(raw).items:
                for part in definitions[item.definition_id].parts:
                    point = expected.pop((item.stable_id, part.stable_id))
                    shape = shapes[point.definition_id]
                    require(item.id==point.id and item.yaw_deg==point.yaw_deg, "eager identity")
                    maximum = max(maximum, *(abs(x-y) for x,y in zip(item.position_cm, point.position_cm, strict=True)))
                    if shape.layer in (pb.HEIGHT,pb.ROUTE):
                        part.geometry.ClearField("indices")
                        samples += 1
                    require(part==shape.part,"eager part/material "+point.id)
        require(not stream.read(1) and not expected and maximum<=1.e-9, "eager parity")
    write_table(output/"projection.csv",[dict(instances=cap.total,components=len(src.items),
                arrays_with_proxy_faces=samples, max_roundtrip_cm=maximum)])


def freeze(package, output):
    output.mkdir(parents=True)
    before = check_build(package, output, "eager")
    src = fixture.source()
    raw = wire.serialize(src)
    (output/"reference.pb").write_bytes(raw)
    with TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as scratch:
        trial = Path(scratch)/"Eager"
        shutil.copytree(package, trial, ignore=shutil.ignore_patterns("Profile", "Saved"))
        maps = trial/"RidgeRide/Maps"
        entry = fixture.legacy(src, output)
        files = {key: (output/name).read_bytes() for key, name in entry.items() if key in wire.STREAMS}
        cap = pb.ObjectDirectory.FromString(files["objects"])
        capacity.install(maps, wire.unpack((maps/wire.CATALOG).read_bytes()), files)
        wire.read_catalog(maps, True)
        stats = capacity.launch(trial, output/"Run", "", dict(instances=len({p.id for p in src.items}),
                                bodies=len(src.items), bindings=0, definitions=len(cap.definitions)), False)
        records = read_table(output/"Run/Saved/Reports/Tests/WorldData/blocks.csv")
        reads = [dict(ordinal=i, offset=b.offset, length=b.length, count=b.count, crc=b.crc32)
                 for i, b in enumerate(cap.blocks)]
        require(len(records) == len(reads) and all(int(r["count"]) == b["count"]
                for r,b in zip(records, reads, strict=True)), "eager reader block coverage")
        write_table(output/"eager-reads.csv", reads)
        write_table(output/"baseline.csv", [dict(version=before["Version"], source=digest(raw),
                    directory=len(files["objects"]), payload=len(files["instances"]), **stats)])
    require(before == check_build(package, output, "after"), "eager package changed")
    audit_eager(output)
    print("Frozen", digest(raw), stats)


INDEX = LAB+".partition.pb"
PAGES = LAB+".pages.pb"
ARCHIVE = (INDEX, PAGES)


def stage(folder, manifest, index, payload, *, refresh=True):
    (folder/INDEX).write_bytes(wire.serialize(index))
    (folder/PAGES).write_bytes(payload)
    data = deepcopy(manifest)
    for record in data.files:
        if record.name == INDEX or (record.name == PAGES and refresh):
            record.length, record.crc32 = wire.checksum(folder/record.name)
    (folder/wire.CATALOG).write_bytes(wire.wrap(data))


def add_queries(case):
    boxes = fixture.queries()
    for name, bounds in boxes.items():
        case.queries.add(id=name, boxes=bounds, names=name in {"bridge","negative","rail_east","summit"})
    case.queries.add(id="outside", boxes=[pb.Extent(lo=[1e6]*3, hi=[1e6]*3)])
    case.queries.add(id="whole", boxes=[pb.Extent(lo=[-4e6]*3, hi=[4e6]*3)], names=True)
    for layer in range(pb.HEIGHT, pb.AUDIO+1):
        case.queries.add(id=f"layer{layer}", boxes=boxes["near"]+boxes["summit"], layer=layer)


def positive(src, suite, root, maps, manifest, report):
    rows = []
    for name, size, shift, limit in (("Active",1000,0,256), ("Shift",777,-123,37), ("Large",4096,697,64)):
        folder = root/name
        folder.mkdir()
        options = dict(cell_cm=size, shift_cm=shift, limit=limit)
        if name == "Shift":
            options.update(empty_cells=[(pb.OBJECT,-128,-128)])
        index = compile_partition(src, folder, **options)
        payload = (folder/PAGES).read_bytes()
        stage(folder, manifest, index, payload)
        require(verify_partition(folder, LAB) == index, name)
        for retry in ("Repeat", "Reverse"):
            target = folder/retry
            target.mkdir()
            alternate = deepcopy(src)
            if retry == "Reverse":
                alternate.items.reverse()
                alternate.shapes.reverse()
                alternate.assets.reverse()
            compile_partition(alternate, target, **options)
            for file in ARCHIVE:
                require((target/file).read_bytes() == (folder/file).read_bytes(), f"{name} {retry} {file}")
        if name == "Active":
            for file in ARCHIVE:
                require((folder/file).read_bytes() == (maps/file).read_bytes(), f"Data-only changed {file}")
        else:
            require(payload != (maps/PAGES).read_bytes(), "Unchanged layout")
        add_queries(suite.cases.add(folder=name))
        rows.append(dict(case=name,cell=size,shift=shift,limit=limit,pages=len(index.pages),
                         components=index.total,directory=(folder/INDEX).stat().st_size,
                         directory_sha=digest((folder/INDEX).read_bytes()), bytes=len(payload), sha=digest(payload)))
    write_table(report/"layouts.csv", rows)


def precision(suite, root, manifest):
    # A point on a six-decimal rounding tie changed coverage after a grid shift
    # when local translation discarded its residual. Exercise a >1 MiB shared
    # sample array independently of the 1 MiB instance and label page limit.
    data = pb.PartitionSource(major=1, scene_id=LAB)
    for key in ("Point","Grid"):
        shape = data.shapes.add(id=key, layer=pb.HEIGHT)
        shape.part.CopyFrom(pb.Part(role="support", material_id="Packed", part_id="Elevation",
                                    stable_id=capacity.stable("Elevation")))
        count = 1 if key=="Point" else 45000
        shape.part.geometry.xyz_cm.extend(k for i in range(count) for k in (i%300,i//300,0))
        data.items.add(id=key, definition_id=key, stable_id=capacity.stable(key), yaw_deg=0,
                       position_cm=(-1.0000005,0,0) if key=="Point" else (3999701,0,0))
    for i,(size,shift) in enumerate(((1000,0),(777,-123),(4096,697))):
        folder = root/f"Tie{i}"
        folder.mkdir()
        index = compile_partition(data,folder,cell_cm=size,shift_cm=shift)
        require(max(p.block.length for p in index.pages if p.shape_id)>1<<20, "Large definition missing")
        stage(folder,manifest,index,(folder/PAGES).read_bytes())
        verify_partition(folder,LAB)
        case = suite.cases.add(folder=folder.name)
        for name,x in (("tie",-1.000001),("miss",-1.),("edge",4000000.)):
            case.queries.add(id=name, boxes=[pb.Extent(lo=[x,0,0],hi=[x,0,0])], names=True)
    return data


def source_checks(report):
    rows = []
    for name,reason in (("duplicate","Duplicate component"), ("shifted","Conflicting transforms"),
            ("id","invalid identity"), ("unknown","invalid identity"), ("part","shape identity"),
            ("edge","Transformed coordinates"), ("block","options"), ("count","options")):
        src = fixture.source()
        if name=="duplicate":
            src.items.append(src.items[0])
        if name=="shifted":
            src.items[1].position_cm[1] += 1
        if name=="id":
            src.items[0].stable_id ^= 1
        if name=="unknown":
            src.items[0].definition_id = "Missing"
        if name=="part":
            src.shapes[0].part.stable_id ^= 2
        if name=="edge":
            src.items[-1].position_cm[0] = 3999000.01
        dest = report/"Invalid"/name
        dest.mkdir(parents=True)
        try:
            compile_partition(src,dest,limit={"block":257,"count":0}.get(name,256))
        except ValueError as e:
            require(reason in str(e) and not list(dest.iterdir()), str(e))
            rows.append(dict(case=name,reason=str(e)))
        else:
            raise AssertionError("Invalid source "+name)
    write_table(report/"source-rejections.csv",rows)


def failures(suite, root, maps, manifest, report):
    original = pb.PartitionIndex.FromString((maps/INDEX).read_bytes())
    stream = (maps/PAGES).read_bytes()
    boxes = fixture.queries()
    rejected = []
    for mode, reason, query in (("Version","major",""), ("Identity","identity",""),
            ("Overlap","offset",""), ("Truncated","length",""), ("Mixed","crc32",""),
            ("BadRef","dependencies",""), ("FarDamage","crc32","summit"),
            ("BadName","crc32","bridge"), ("BadOrdinal","ordinal","complex"),
            ("BadMesh","body","complex"), ("BadMaterial","material_id","complex"), ("BadPageVersion","major","complex"),
            ("BadTransform","position","complex")):
        index = deepcopy(original)
        data = bytearray(stream)
        folder = root/mode
        folder.mkdir()
        if mode == "Version":
            index.major += 1
        elif mode == "Identity":
            index.identity_version += 1
        elif mode == "Overlap":
            index.pages[-1].block.offset -= 1
        elif mode == "Truncated":
            data.pop()
        elif mode == "Mixed":
            index = pb.PartitionIndex.FromString((root/"Shift"/INDEX).read_bytes())
        elif mode == "BadRef":
            next(p for p in index.pages if p.dependencies).dependencies[0] = "Absent"
        else:
            bridge = capacity.stable("BridgeA")
            def target(p):
                if mode == "FarDamage":
                    return p.layer == pb.DISTANT
                if mode == "BadName":
                    return p.first_id <= bridge <= p.last_id
                if mode in {"BadMesh","BadMaterial"}:
                    return p.shape_id == "LongRoad"
                return "LongRoad" in p.dependencies
            i = next(i for i,p in enumerate(index.pages) if target(p))
            b = index.pages[i].block
            if mode in {"FarDamage","BadName"}:
                data[b.offset+b.length-1] ^= 1
            else:
                page = pb.Page.FromString(bytes(data[b.offset:b.offset+b.length]))
                if mode == "BadMesh":
                    page.shape.groups[0].triangles[0] = 9000
                elif mode == "BadMaterial":
                    page.shape.part.material_id = "Absent"
                elif mode == "BadOrdinal":
                    page.ordinal += 1
                elif mode == "BadTransform":
                    page.items[0].yaw_deg = float("nan")
                else:
                    page.major = 2
                raw = wire.serialize(page)
                data[b.offset:b.offset+b.length] = raw
                for rest in list(index.pages)[i+1:]:
                    rest.block.offset += len(raw)-b.length
                b.length, b.crc32 = len(raw), crc32(raw)
                index.length, index.stream_crc32 = len(data), crc32(data)
        stage(folder, manifest, index, data, refresh=mode not in {"BadName","FarDamage"})
        try:
            verify_partition(folder, LAB, {m["name"] for m in wire.read_physics(maps)["materials"]})
        except ValueError as exc:
            rejected.append(dict(case=mode, error=str(exc)))
        else:
            raise AssertionError("Pack accepted "+mode)
        case = suite.cases.add(folder=mode)
        if query:
            if mode in {"FarDamage","BadName"}:
                case.queries.add(id="near", boxes=boxes["near"])
            case.queries.add(id="reject", boxes=boxes[query], names=mode=="BadName", rejection=reason)
            case.queries.add(id="retry", boxes=boxes["negative"])
        else:
            case.rejection = reason
    write_table(report/"offline-rejections.csv", rejected)


def compare(src, suite, root, report, tie):
    queries, transfers = [], []
    cache = {}
    for case in suite.cases:
        source = tie if case.folder.startswith("Tie") else src
        shapes = {s.id: s for s in source.shapes}
        folder = root/case.folder
        index = pb.PartitionIndex.FromString((folder/INDEX).read_bytes())
        for query in case.queries:
            label = f"{case.folder} {query.id}"
            result = probe.RegionResult.FromString((folder/(query.id+".result.pb")).read_bytes())
            touched = set()
            labels = 0
            for n, read in enumerate(result.reads):
                ref = index.pages[read.page]
                b = ref.block
                require((read.offset,read.length) == (b.offset,b.length) and read.page not in touched,
                        label+" unexpected or repeated read")
                touched.add(read.page)
                if ref.first_id:
                    labels += 1
                require(bool(ref.first_id) == (n >= result.before_names), label+" unsolicited name table")
                transfers.append(dict(case=case.folder, query=query.id, seq=n, page=read.page,
                    offset=read.offset, length=read.length, layer=ref.layer, shape=ref.shape_id, labels=bool(ref.first_id)))
            error = 0.
            if query.rejection:
                require(query.rejection in result.error and not result.items and not result.shapes, label)
            else:
                key = (source is tie,tuple(wire.serialize(box) for box in query.boxes))
                if key not in cache:
                    cache[key] = fixture.expected(source, query.boxes)
                expected = [p for p in cache[key] if not query.layer or shapes[p.definition_id].layer == query.layer]
                require(not result.error and len(expected) == len(result.items), label+" count")
                for actual,item in zip(result.items,expected,strict=True):
                    require(actual.HasField("yaw_deg") and actual.yaw_deg == item.yaw_deg and
                            actual.stable_id == item.stable_id and actual.definition_id == item.definition_id and
                            actual.id == (item.id if query.names else ""), label+" "+item.id)
                    error = max(error, *(abs(a-b) for a,b in zip(actual.position_cm,item.position_cm,strict=True)))
                require(error == 0, label+" transform")
                keys = {p.definition_id for p in expected}
                require(len(result.shapes) == len(keys) and {s.id for s in result.shapes} == keys, label+" definitions")
                for shape in result.shapes:
                    shape.ClearField("groups")
                    require(shape == shapes[shape.id], label+" geometry/material "+shape.id)
                # Enumerate independently which pages intersect and which additional
                # definitions/name ranges are needed. No touching unrelated intervals.
                def intersects(a,b):
                    return all(x <= y and z <= w for x,y,z,w in zip(a.lo,b.hi,b.lo,a.hi,strict=True))
                required = {i for i,p in enumerate(index.pages) if p.shape_id in keys or
                            (p.layer and (not query.layer or query.layer == p.layer) and
                             any(intersects(p.bounds,b) for b in query.boxes)) or
                            (query.names and p.first_id and any(p.first_id <= v.stable_id <= p.last_id for v in expected))}
                require(required == touched, label+f" I/O mismatch {required ^ touched}")
                if query.id == "near":
                    require(not labels and not any(index.pages[i].layer == pb.DISTANT or
                            index.pages[i].shape_id=="Summit" or
                            (index.pages[i].layer and index.pages[i].bounds.lo[0]>3900000) for i in touched), label)
                if query.id == "bridge":
                    require(len(result.items)==4 and labels==1 and
                            {"overpassWestPier","overpassEastPier"} <= keys, label)
                if query.id == "complex":
                    faces = set(result.single_candidates)
                    require(len(faces)==result.candidates < 4096 and {2046,2047,2048,2049} <= faces, label)
                if query.id == "empty" and case.folder == "Shift":
                    require(len(touched)==1 and not result.items, label)
            queries.append(dict(case=case.folder, query=query.id, hits=len(result.items), pages=len(touched),
                bytes=sum(r.length for r in result.reads), labels=labels, candidates=result.candidates,
                read_ms=result.read_ms, max_error_cm=error, error=result.error))
    for layout in ("Active","Shift","Large"):
        def order(query):
            return [r["page"] for r in transfers if r["case"]==layout and r["query"]==query]
        require(order("overlap") != order("reverse") and set(order("overlap")) == set(order("reverse")),
                "Assembly order did not change")
    write_table(report/"queries.csv", queries)
    write_table(report/"reads.csv", transfers)
    print("PASS",len(queries),"queries",len(transfers),"reads")


def deny(stream, start, length):
    stream.seek(start)
    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, length)
    with Path(stream.name).open("rb", buffering=0) as other:
        other.seek(start)
        try:
            other.read(1)
        except OSError:
            return
    raise AssertionError("Range lock ineffective")


def guarded(trial, maps, report, expected):
    # Leave only the assignment and shared definition of LongRoad readable.
    # A deliberate summit read must fail, then the same road must still resolve.
    dest = report/"Guard"
    root = dest/"Saved/Temp/Partition"
    folder = root/"Active"
    folder.mkdir(parents=True)
    suite = probe.SpatialSuite()
    case = suite.cases.add(folder="Active")
    boxes = fixture.queries()
    for query in ("first","again"):
        case.queries.add(id=query, boxes=boxes["complex"])
        if query == "first":
            case.queries.add(id="locked", boxes=boxes["summit"], rejection="read")
    (root/"suite.pb").write_bytes(wire.serialize(suite))
    index = pb.PartitionIndex.FromString((maps/INDEX).read_bytes())
    allowed = {i for i,p in enumerate(index.pages) if p.shape_id=="LongRoad" or "LongRoad" in p.dependencies}
    require(len(allowed)==2, "Expected two pages")
    with (maps/PAGES).open("rb", buffering=0) as stream:
        intervals = []
        for i,p in enumerate(index.pages):
            b = p.block
            if i not in allowed:
                deny(stream,b.offset,b.length)
            intervals.append(dict(page=i,offset=b.offset,length=b.length,locked=i not in allowed))
        write_table(dest/"locks.csv",intervals)
        execute(trial,dest, empty_spawn=True)
    for query in ("first","again","locked"):
        actual = probe.RegionResult.FromString((folder/(query+".result.pb")).read_bytes())
        if query=="locked":
            require("read" in actual.error and not actual.items and len(actual.reads)==1 and
                    actual.reads[0].page not in allowed, "Locked range should fail")
        else:
            actual.ClearField("read_ms")
            require(actual==expected, query+" guarded read")
    print("PASS startup locked full stream, query locked",len(index.pages)-2,"pages")


def startup(trial, report):
    # Match the G15 eager audit and allow EndPlay to flush ready_ms.
    dest = report/"Startup"
    dest.mkdir()
    # Exercise directory startup with no local payload. Keep the entire stream
    # locked, including the area around the original bridge.
    args = [str(trial/"RidgeRide.exe"), "--scene", LAB, "--quick_start", "1", "--spawn_xyz", "250,-40,0", "-nullrhi",
            "-nosound", "-unattended", "-forcelogflush", "-LogCmds=LogRideBaseline Verbose",
            f"-abslog={dest/'game.log'}", f"-UserDir={dest}",
            "-ExecCmds=Automation Now;RunTests RidgeRide.Launch.CurrentScene", "-seconds=2"]
    (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    result = Monitor(dest)(args, cwd=trial, timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(result.returncode==0 and "Result={Success} Name={CurrentScene}" in log and
            "SpatialDirectory scene=" in log and "RidgeReady scene=CollisionLab" in log and
            "WorldCapacity instances=" not in log and "LogTemp: Error:" not in log, "Startup")
    raw = dest/"Saved/Reports/Tests/WorldData"
    load, = read_table(raw/"load.csv")
    require(not (raw/"blocks.csv").exists() or not read_table(raw/"blocks.csv"), "Eager assembly")
    return float(load["ready_ms"])


def execute(trial,dest, *, empty_spawn=False):
    args = [str(trial/"RidgeRide.exe"), "--scene", LAB, "--quick_start", "1", "-nullrhi", "-unattended",
            "-nosound", "-forcelogflush", "-LogCmds=LogRideBaseline Verbose", f"-UserDir={dest}",
            f"-abslog={dest/'game.log'}", "-ExecCmds=Automation RunTests RidgeRide.Protocol.Partition;Quit",
            "-TestExit=Automation Test Queue Empty"]
    if empty_spawn:
        args += ["--spawn_xyz", "250,-40,0"]
    (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    result = Monitor(dest)(args, cwd=trial, timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(result.returncode == 0 and "Result={Success} Name={Partition}" in log and
            "RidgeReady scene=CollisionLab" in log and "SpatialDirectory scene=" in log and
            not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail",log),str(dest))
    return log


def first_use(trial, baseline, report):
    """Repeat directory and first-region observations without concurrent suites."""
    report.mkdir(parents=True)
    installed = check_build(trial, report, "spatial")
    require(installed == plain.read_json(baseline/"spatial-BuildInfo.json"), "Experiment mismatch")
    ready = startup(trial,report)
    dest = report/"Run"
    root = dest/"Saved/Temp/Partition"
    (root/"Active").mkdir(parents=True)
    suite = probe.SpatialSuite()
    suite.cases.add(folder="Active").queries.add(id="near",boxes=fixture.queries()["near"])
    (root/"suite.pb").write_bytes(wire.serialize(suite))
    log = execute(trial,dest)
    def read(folder):
        path = folder/"Run/Saved/Temp/Partition/Active/near.result.pb"
        result = probe.RegionResult.FromString(path.read_bytes())
        ms = result.read_ms
        result.ClearField("read_ms")
        return result,ms
    result,ms = read(report)
    require(result==read(baseline)[0], "First local query changed")
    directory = float(re.search(r"SpatialDirectory scene=.*? open_ms=([0-9.]+)",log)[1])
    write_table(report/"first.csv", [dict(startup_ready_ms=ready,open_ms=directory,
                first_region_ms=ms,open_plus_read_ms=directory+ms,
                index_bytes=(trial/"RidgeRide/Maps"/INDEX).stat().st_size,
                first_region_bytes=sum(r.length for r in result.reads))])
    require(installed == check_build(trial,report,"after"), "Changed experiment")
    print("PASS repeated first region",len(result.items),"hits")


def run(package, reference, report):
    report.mkdir(parents=True)
    original = check_build(package, report, "base")
    pointer = plain.CURRENT.read_bytes()
    src = pb.PartitionSource.FromString((reference/"reference.pb").read_bytes())
    require(src == fixture.source() and digest(wire.serialize(src))==read_table(reference/"baseline.csv")[0]["source"],
            "Frozen source mismatch")
    workspace = ROOT/"Saved/Temp/WorldData"/report.name
    workspace.mkdir(parents=True)
    plain.fixture(workspace, plain.PLAIN, LAB, None, None)
    path = workspace/"Assets/Maps"/LAB/"Partition.pb"
    path.write_bytes(wire.serialize(src))
    trial, _ = plain.publish(package,workspace,report,"Spatial")
    maps = trial/"RidgeRide/Maps"
    wire.read_catalog(maps, True)
    installed = check_build(trial, report, "spatial")
    require(installed["BaseVersion"]==original["Version"], "Wrong base")
    # Any attempted payload read during startup must fail, even speculative reads.
    with (maps/PAGES).open("rb",buffering=0) as stream:
        deny(stream,0,(maps/PAGES).stat().st_size)
        ready_ms = startup(trial, report)
    # A real second data-only build. Alter only one remote placement, preserving file sizes.
    change = deepcopy(src)
    require(change.items[-1].id == "SummitProxy", "Unexpected last instance")
    change.items[-1].position_cm[2] += 10
    path.write_bytes(wire.serialize(change))
    updated, _ = plain.publish(package,workspace,report,"Updated")
    newer = updated/"RidgeRide/Maps"
    wire.read_catalog(newer, True)
    changed = check_build(updated, report, "updated")
    size,crc = wire.checksum(maps/PAGES)
    size2,crc2 = wire.checksum(newer/PAGES)
    require(size==size2 and crc!=crc2, "Need a same-length but distinct update")
    manifest = wire.unpack((maps/wire.CATALOG).read_bytes())
    dest = report/"Run"
    root = dest/"Saved/Temp/Partition"
    root.mkdir(parents=True)
    suite = probe.SpatialSuite()
    source_checks(report)
    positive(src, suite, root, maps, manifest, report)
    tie = precision(suite,root,manifest)
    failures(suite, root, maps, manifest, report)
    stale = root/"Stale"
    stale.mkdir()
    for file in (INDEX, wire.CATALOG):
        shutil.copyfile(newer/file, stale/file)
    shutil.copyfile(maps/PAGES, stale/PAGES)
    try:
        verify_partition(stale, LAB)
    except ValueError as exc:
        require("length/CRC" in str(exc), str(exc))
        (report/"mismatch.txt").write_text(str(exc), encoding="utf8")
    else:
        raise AssertionError("Stale stream accepted")
    case = suite.cases.add(folder="Stale")
    case.queries.add(id="near", boxes=fixture.queries()["near"])
    case.queries.add(id="reject", boxes=fixture.queries()["summit"], rejection="crc32")
    for case in suite.cases:
        shutil.copyfile(maps/wire.PHYSICS, root/case.folder/wire.PHYSICS)
    (root/"suite.pb").write_bytes(wire.serialize(suite))
    log = execute(trial,dest)
    expected = probe.RegionResult.FromString((root/"Active/complex.result.pb").read_bytes())
    expected.ClearField("read_ms")
    guarded(trial,maps,report,expected)
    compare(src, suite, root, report, tie)
    open_ms = float(re.search(r"SpatialDirectory scene=.*? open_ms=([0-9.]+)",log)[1])
    first = next(r for r in read_table(report/"queries.csv") if r["case"]=="Active" and r["query"]=="near")
    write_table(report/"first.csv", [dict(startup_ready_ms=ready_ms, open_ms=open_ms,
                first_region_ms=first["read_ms"], open_plus_read_ms=open_ms+float(first["read_ms"]),
                index_bytes=(maps/INDEX).stat().st_size, first_region_bytes=first["bytes"])])
    require(changed == check_build(updated,report,"updated-after"), "Modified update")
    with plain.negative_copy(trial, workspace) as broken:
        other = broken/"RidgeRide/Maps"
        for mode in ("Version","Overlap","Truncated","Mixed"):
            for file in (wire.CATALOG,*ARCHIVE):
                shutil.copyfile(root/mode/file, other/file)
            runtime.launch(broken,report,mode,"partition.pb")
    require(installed==check_build(trial,report,"spatial-after") and
            original==check_build(package,report,"base-after") and pointer==plain.CURRENT.read_bytes(),
            "Modified base or experiment")
    print("PASS partition",installed["Version"])


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    {"freeze":freeze, "audit":audit_eager, "run":run, "cost":costs.run, "first":first_use}[mode](*(Path(v).resolve() for v in args))
