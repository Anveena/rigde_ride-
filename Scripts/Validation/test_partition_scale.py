"""Exercise the G15 million-instance boundary through the G19 partition path."""
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_partition import (pb, probe, capacity, check_build, wire, compile_partition, verify_partition,
                                  execute, LAB, PAGES, INDEX, require, write_table)


def position(i):
    return (i%1000*10-5000, i//1000*10-5000, 0)


def build(folder):
    data = pb.PartitionSource(scene_id=LAB, major=1)
    shape = data.shapes.add(id="Marker", layer=pb.OBJECT)
    shape.part.CopyFrom(pb.Part(role="solid", part_id="Face", stable_id=capacity.stable("Face"),
                                material_id="Granite", geometry=pb.Geometry(
                                    xyz_cm=[0,0,0,1,0,0,0,1,0], indices=[0,1,2])))
    for i in range(1000001):
        key = f"Post_{i}"
        data.items.add(id=key, stable_id=capacity.stable(key), definition_id=shape.id,
                       position_cm=position(i), yaw_deg=0)
    print("Compiling", len(data.items), flush=True)
    return compile_partition(data, folder, cell_cm=160)


def run(package, report):
    report.mkdir(parents=True)
    info = check_build(package,report,"before")
    root = report/"Saved/Temp/Partition"
    folder = root/"Million"
    folder.mkdir(parents=True)
    maps = package/"RidgeRide/Maps"
    manifest = wire.unpack((maps/wire.CATALOG).read_bytes())
    entry = next(s for s in manifest.scenes if s.id==LAB)
    for field in wire.STREAMS:
        if entry.HasField(field):
            manifest.files.remove(next(f for f in manifest.files if f.name==getattr(entry,field)))
            entry.ClearField(field)
    index = build(folder)
    print("Verifying",len(index.pages),"pages",index.length,"bytes",flush=True)
    shutil.copyfile(maps/wire.PHYSICS,folder/wire.PHYSICS)
    require(index == verify_partition(folder,LAB,{m["name"] for m in wire.read_physics(folder)["materials"]}),
            "offline mismatch")
    for field, name in (("partition",INDEX),("pages",PAGES)):
        setattr(entry,field,name)
        size,crc = wire.checksum(folder/name)
        manifest.files.add(name=name,kind=field,major=1,length=size,crc32=crc)
    (folder/wire.CATALOG).write_bytes(wire.wrap(manifest))
    suite = probe.SpatialSuite()
    case = suite.cases.add(folder=folder.name)
    points = {"last":1000000,"first":0,"origin":500500,"penultimate":999999}
    for key, i in points.items():
        xyz = position(i)
        case.queries.add(id=key,boxes=[pb.Extent(lo=xyz,hi=xyz)],names=True)
    (root/"suite.pb").write_bytes(wire.serialize(suite))
    execute(package,report)
    rows = []
    for key,i in points.items():
        result = probe.RegionResult.FromString((folder/(key+".result.pb")).read_bytes())
        name = f"Post_{i}"
        item, = result.items
        loaded, = result.shapes
        require(not result.error and item.id==name and item.stable_id==capacity.stable(name) and
                tuple(item.position_cm)==position(i) and item.definition_id==loaded.id=="Marker" and
                loaded.part.stable_id==capacity.stable("Face") and list(result.single_candidates)==[0],key)
        require(len(result.reads)==3 and result.before_names==2,"Expected only local, shared and name pages")
        for read in result.reads:
            ref = index.pages[read.page]
            require((read.offset,read.length)==(ref.block.offset,ref.block.length),key)
            if ref.first_id:
                require(ref.first_id<=item.stable_id<=ref.last_id, key)
            rows.append(dict(query=key,instance=name,stable_id=item.stable_id,page=read.page,offset=read.offset,
                             length=read.length,kind="name" if ref.first_id else "shape" if ref.shape_id else "instance"))
    write_table(report/"reads.csv",rows)
    require(check_build(package,report,"after")==info,"Base modified")
    print("PASS",index.total,"components",len(index.pages),"pages",len(rows),"reads")


if __name__=="__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:]))
