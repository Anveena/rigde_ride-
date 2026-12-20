"""Offline compiler and exhaustive package check. Runtime opens only the index, then requested pages."""
from collections import defaultdict
from math import cos, floor, nextafter, radians, sin
from zlib import crc32

from environment import require
from world_messages import BLOCK, MAX_BLOCK_BYTES, message_bytes, pb, verify_geometry
from world_objects import INT32_MAX, MAX_CM, stable_id, valid_name
import partition_cost
from google.protobuf.message import DecodeError


SCALES = {pb.HEIGHT: 2, pb.DISPLAY: 2, pb.ROAD: 2, pb.ROUTE: 2, pb.DISTANT: 8}


def extent(points):
    axes = tuple(zip(*points))
    return pb.Extent(lo=map(min, axes), hi=map(max, axes))


def vertices(geometry):
    xyz = iter(geometry.xyz_cm)
    return list(zip(xyz, xyz, xyz, strict=True))


def face_groups(points, indices):
    """Split on the longest local centroid axis. Preserve original face numbers and winding."""
    faces = iter(indices)
    triangles = list(zip(faces, faces, faces, strict=True))
    centers = [tuple(sum(points[i][d] for i in tri) / 3 for d in range(3)) for tri in triangles]

    def split(ids):
        if len(ids) <= 8:
            yield pb.FaceGroup(triangles=ids, bounds=extent(points[i] for t in ids for i in triangles[t]))
            return
        box = extent(centers[t] for t in ids)
        axis = max(range(3), key=lambda d: box.hi[d] - box.lo[d])
        ids.sort(key=lambda t: centers[t][axis])
        middle = len(ids) // 2
        yield from split(ids[:middle])
        yield from split(ids[middle:])

    if triangles:
        yield from split(list(range(len(triangles))))


def check_shape(shape, parts):
    part = shape.part
    require(valid_name(shape.id) and pb.HEIGHT <= shape.layer <= pb.DISTANT and
            valid_name(part.role) and valid_name(part.material_id) and
            part.stable_id and part.stable_id == stable_id(part.part_id) and
            parts.setdefault(part.stable_id, part.part_id.lower()) == part.part_id.lower(),
            f"{shape.id}: shape identity, layer, role or material")
    require(all(valid_name(a) for a in shape.assets) and len(set(shape.assets)) == len(shape.assets),
            f"{shape.id}: duplicate or invalid asset")
    g = part.geometry
    if shape.layer in (pb.HEIGHT, pb.ROUTE):
        require(not g.indices and len(g.xyz_cm) >= (6 if shape.layer == pb.ROUTE else 3) and
                len(g.xyz_cm) % 3 == 0 and all(abs(x) <= MAX_CM for x in g.xyz_cm),
                f"{shape.id}: invalid samples")
    else:
        verify_geometry(g)
    return vertices(g)


def world_bounds(points, position, yaw):
    c, s = cos(radians(yaw)), sin(radians(yaw))
    x, y, z = position
    box = extent((round(x+c*u-s*v, 6), round(y+s*u+c*v, 6), round(z+w, 6)) for u,v,w in points)
    require(min(box.lo) >= -MAX_CM and max(box.hi) <= MAX_CM, "Transformed coordinates outside world domain")
    return box


def owner(layer, position, bounds, cell, shift):
    size = cell * SCALES.get(layer, 1)
    while size < max(bounds.hi[i]-bounds.lo[i] for i in (0, 1)):
        size *= 2
    # Integral boundaries avoid rounding a point just left of the origin into the next cell.
    xy = [max(-MAX_CM, shift+size*((floor(p)-shift)//size)) for p in position[:2]]
    return layer, size, (*xy, 0)


def page_ref(page, key=None):
    if page.HasField("shape"):
        return pb.PageRef(shape_id=page.shape.id)
    if page.labels:
        return pb.PageRef(first_id=page.labels[0].stable_id, last_id=page.labels[-1].stable_id)
    layer, size, (x, y, z) = key
    if page.items:
        bounds = extent(p for row in page.items for p in (row.bounds.lo, row.bounds.hi))
    else:
        bounds = pb.Extent(lo=(x, y, -MAX_CM), hi=(min(x+size, MAX_CM), min(y+size, MAX_CM), MAX_CM))
    return pb.PageRef(layer=layer, cell_cm=size, origin_cm=(x, y, z), bounds=bounds,
                      dependencies=sorted({row.definition_id for row in page.items}))


def write_pages(stream, index, shapes, names, cells, limit):
    def append(page, key=None):
        page.major, page.ordinal = 1, len(index.pages)
        raw = message_bytes(page)
        require(page.HasField("shape") or len(raw) <= MAX_BLOCK_BYTES, f"Page {page.ordinal}: oversized block")
        ref = page_ref(page, key)
        count = 1 if page.HasField("shape") else len(page.items) + len(page.labels)
        ref.block.CopyFrom(pb.Block(offset=stream.tell(), length=len(raw), count=count, crc32=crc32(raw)))
        index.pages.append(ref)
        stream.write(raw)
        index.stream_crc32 = crc32(raw, index.stream_crc32)

    for key in sorted(shapes):
        append(pb.Page(shape=shapes[key]))
    ids = sorted(names)
    for i in range(0, len(ids), limit):
        append(pb.Page(labels=[pb.Label(stable_id=n, name=names[n]) for n in ids[i:i+limit]]))
    for key, rows in sorted(cells.items()):
        if not rows:
            append(pb.Page(), key)
        rows.sort(key=lambda row: (row.stable_id, row.definition_id))
        for i in range(0, len(rows), limit):
            append(pb.Page(items=rows[i:i+limit]), key)
    index.length = stream.tell()


def register(seen, rows, number, shape, position, yaw):
    key = number, shape.part.stable_id
    require(key not in seen, f"Duplicate component {key}")
    seen.add(key)
    transform = (*position, yaw)
    previous = rows.setdefault(number, transform)
    require(previous == transform, f"Conflicting transforms for {number}")


def compile_partition(source, folder, *, cell_cm=1000, shift_cm=0, limit=256, budget_bytes=1 << 30,
                      report=None, empty_cells=()):
    """Compile an isolated PartitionSource. One owner per component, sparse empty cells by default."""
    require(source.major == 1 and valid_name(source.scene_id) and 0 < len(source.items) <= INT32_MAX,
            "Invalid partition source, scene_id or total")
    require(type(cell_cm) is int and 1 <= cell_cm <= MAX_CM and type(shift_cm) is int and
            abs(shift_cm) <= MAX_CM and type(limit) is int and 1 <= limit <= BLOCK, "Invalid partition options")
    index = pb.PartitionIndex(major=1, identity_version=1, scene_id=source.scene_id, total=len(source.items))
    shapes, points, parts = {}, {}, {}
    ids = set()
    for shape in source.shapes:
        require(shape.id.lower() not in ids and not shape.groups, f"{shape.id}: duplicate shape or authored groups")
        ids.add(shape.id.lower())
        points[shape.id] = check_shape(shape, parts)
        compiled = shapes[shape.id] = pb.Shape()
        compiled.CopyFrom(shape)
        compiled.assets.sort()
        compiled.groups.extend(face_groups(points[shape.id], shape.part.geometry.indices))

    names, transforms, seen = {}, {}, set()
    cells = defaultdict(list)
    costs = []
    for item in source.items:
        number, key, pos, yaw = item.stable_id, item.definition_id, item.position_cm, item.yaw_deg
        require(number and number == stable_id(item.id) and names.setdefault(number, item.id) == item.id and
                key in shapes and len(pos) == 3 and all(abs(p) <= MAX_CM for p in pos) and
                item.HasField("yaw_deg") and abs(yaw) <= 360, f"{item.id}: invalid identity, shape or transform")
        shape = shapes[key]
        register(seen, transforms, number, shape, pos, yaw)
        box = world_bounds(points[key], pos, yaw)
        cell = owner(shape.layer, pos, box, cell_cm, shift_cm)
        # A tiny negative coordinate can round to the exclusive upper edge after translation.
        # Retain the rounding residual. Re-quantizing a reconstructed half-microcentimetre
        # tie could otherwise change closed boundary inclusion when the grid moves.
        local = [min(p-o, nextafter(cell[1], 0.)) for p,o in zip(pos[:2], cell[2])] + [pos[2]]
        decoded = [p+o for p,o in zip(local, cell[2])]
        residual = [p-d for p,d in zip(pos,decoded)] if decoded != list(pos) else []
        cells[cell].append(pb.Placement(stable_id=number, definition_id=key, local_cm=local,
                                        residual_cm=residual, yaw_deg=yaw, bounds=box))
        costs.append((item, box))
    for layer, x, y in empty_cells:
        size = cell_cm * SCALES.get(layer, 1)
        origin = (shift_cm+x*size, shift_cm+y*size, 0)
        key = layer, size, origin
        require(pb.HEIGHT <= layer <= pb.DISTANT and key not in cells and
                all(type(p) is int and abs(p) <= MAX_CM for p in origin), f"Invalid empty cell {key}")
        cells[key] = []
    partition_cost.audit(source, costs, cell_cm, shift_cm, budget_bytes, report)
    with (folder/f"{source.scene_id}.pages.pb").open("xb") as stream:
        write_pages(stream, index, shapes, names, cells, limit)
    with (folder/f"{source.scene_id}.partition.pb").open("xb") as out:
        out.write(message_bytes(index))
    return index


def decode(message, data, where):
    try:
        return message.FromString(data)
    except DecodeError as exc:
        raise ValueError(f"{where}: malformed {message.DESCRIPTOR.name}") from exc


def read_pages(stream, index):
    """Full offline walk. The runtime never runs this validation pass."""
    checksum = 0
    for ordinal, ref in enumerate(index.pages):
        b = ref.block
        prefix = f"{index.scene_id}: page {ordinal} at {stream.tell()}"
        require(b.HasField("offset") and b.offset == stream.tell() and b.HasField("crc32") and
                0 < b.length <= (INT32_MAX if ref.shape_id else MAX_BLOCK_BYTES) and
                b.offset+b.length <= index.length and b.count <= BLOCK, f"{prefix}: offset/length/count")
        data = stream.read(b.length)
        require(len(data) == b.length and crc32(data) == b.crc32, f"{prefix}: length/CRC")
        checksum = crc32(data, checksum)
        page = decode(pb.Page, data, prefix)
        count = len(page.items) + len(page.labels) + int(page.HasField("shape"))
        require(page.major == 1 and page.HasField("ordinal") and page.ordinal == ordinal and
                count == b.count and sum((bool(page.items), bool(page.labels), page.HasField("shape"))) <= 1,
                f"{prefix}: major/ordinal/count/kind")
        key = None
        if not page.labels and not page.HasField("shape"):
            o = ref.origin_cm
            require(pb.HEIGHT <= ref.layer <= pb.DISTANT and len(o) == 3 and o[2] == 0 and
                    all(abs(p) <= MAX_CM for p in o) and 0 < ref.cell_cm <= 8*MAX_CM,
                    f"{prefix}: layer/origin/cell")
            key = ref.layer, ref.cell_cm, o
        expected = page_ref(page, key)
        expected.block.CopyFrom(b)
        require(expected == ref, f"{prefix}: metadata mismatch")
        yield prefix, ref, page
    require(stream.tell() == index.length and checksum == index.stream_crc32, "Partition stream length/CRC")


def verify_partition(folder, scene_id, materials=None):
    require(valid_name(scene_id), "Invalid scene_id")
    path = folder/f"{scene_id}.partition.pb"
    require(0 < path.stat().st_size <= INT32_MAX, f"{scene_id}: index length")
    index = decode(pb.PartitionIndex, path.read_bytes(), path)
    path = folder/f"{scene_id}.pages.pb"
    require(index.major == index.identity_version == 1 and index.scene_id == scene_id and
            index.HasField("stream_crc32") and 0 < index.total <= INT32_MAX and
            0 < index.length == path.stat().st_size, f"{scene_id}: partition header or stream length")
    shapes, parts, names, seen, transforms = {}, {}, set(), set(), {}
    ids = set()
    previous = 0
    with path.open("rb") as stream:
        for prefix, ref, page in read_pages(stream, index):
            if page.HasField("shape"):
                shape = page.shape
                require(shape.id.lower() not in ids, f"{prefix}: duplicate shape")
                ids.add(shape.id.lower())
                require(materials is None or shape.part.material_id in materials, f"{prefix}: material_id")
                points = check_shape(shape, parts)
                groups = face_groups(points, shape.part.geometry.indices)
                require(list(shape.groups) == list(groups), f"{prefix}: triangle index mismatch")
                shapes[shape.id] = shape, points
            for label in page.labels:
                require(label.stable_id > previous and label.stable_id == stable_id(label.name),
                        f"{prefix}: unsorted or invalid stable_id")
                previous = label.stable_id
                names.add(previous)
            for row in page.items:
                key, local = row.definition_id, row.local_cm
                require(row.stable_id and key in shapes and ref.layer == shapes[key][0].layer and
                        len(local) == 3 and all(0 <= x < ref.cell_cm for x in local[:2]) and
                        row.HasField("yaw_deg") and abs(row.yaw_deg) <= 360,
                        f"{prefix}: identity, shape, layer or transform")
                shape, points = shapes[key]
                pos = [p+o for p,o in zip(local, ref.origin_cm)]
                if row.residual_cm:
                    require(len(row.residual_cm) == 3 and all(abs(x) <= 1.e-8 for x in row.residual_cm),
                            f"{prefix}: translation residual")
                    pos = [x+r for x,r in zip(pos,row.residual_cm)]
                require(all(abs(x) <= MAX_CM for x in pos) and row.bounds == world_bounds(points, pos, row.yaw_deg),
                        f"{prefix}: world position or bounds")
                register(seen, transforms, row.stable_id, shape, pos, row.yaw_deg)
    require(len(seen) == index.total and names == transforms.keys(), f"{scene_id}: total or label mismatch")
    return index
