"""Offline, conservative zone estimates. Calibrate against observed residency before using as device limits."""
from collections import Counter, defaultdict, deque
from contextlib import ExitStack
from csv import DictWriter
from graphlib import CycleError, TopologicalSorter
from math import floor

from environment import require
from world_messages import pb
from world_objects import MAX_CM, valid_name

KINDS = ("mesh", "texture", "material", "contact")
CONTACT = (pb.HEIGHT, pb.ROAD, pb.VEGETATION, pb.OBJECT)


def dependencies(source):
    """Retain every edge and one deterministic shortest witness per shape and reachable asset."""
    assets = {a.id: a for a in source.assets}
    require(len({key.lower() for key in assets}) == len(source.assets), "Duplicate asset ID")
    for key, a in assets.items():
        require(valid_name(key) and a.kind in KINDS and a.size_bytes, f"Invalid asset cost {key}")
        if a.HasField("region"):
            lo, hi = a.region.lo, a.region.hi
            require(len(lo) == len(hi) == 3 and all(-MAX_CM <= x <= y <= MAX_CM for x, y in zip(lo, hi)),
                    f"Invalid asset region {key}")
        require(len(set(a.hard)) == len(a.hard), f"Duplicate hard reference {key}")
        for child in a.hard:
            require(child in assets, f"Missing hard reference {key} -> {child}")
    try:
        TopologicalSorter({k: a.hard for k, a in assets.items()}).prepare()
    except CycleError as exc:
        raise ValueError("Hard reference cycle: " + " -> ".join(reversed(exc.args[1]))) from exc

    paths = {}
    for shape in source.shapes:
        require(len(set(shape.assets)) == len(shape.assets), f"Duplicate root asset {shape.id}")
        seen = paths[shape.id] = {}
        queue = deque((key, shape.id) for key in sorted(shape.assets))
        while queue:
            key, parent = queue.popleft()
            if key not in seen:
                require(key in assets, f"Missing asset {parent} -> {key}")
                seen[key] = f"{parent} -> {key}"
                queue.extend((child, seen[key]) for child in sorted(assets[key].hard))
    return assets, paths


def spans(events):
    """Events at the start and just beyond the inclusive end. Collapse empty spans."""
    counts = Counter()
    previous = None
    for end, delta in sorted(events.items()):
        if counts:
            yield range(previous, end), counts
        for key, change in delta.items():
            counts[key] += change
            if not counts[key]:
                del counts[key]
        previous = end


def regions(rows, assets, paths, cell, shift):
    # Sweep rectangles rather than materializing long shoulders into every fine cell.
    events = defaultdict(Counter)
    restricted = {s: [k for k in keys if assets[k].HasField("region")] for s, keys in paths.items()}
    for instance, box in rows:
        shape = instance.definition_id
        x, y = (floor((p-shift)/cell) for p in box.lo[:2])
        right, top = (floor((p-shift)/cell) for p in box.hi[:2])
        for key in restricted[shape]:
            asset = assets[key]
            area = asset.region
            # Every covered XY zone must be eligible, even for parts spanning the regional boundary.
            outside = any(floor((box.lo[i]-shift)/cell) < floor((area.lo[i]-shift)/cell) or
                          floor((box.hi[i]-shift)/cell) > floor((area.hi[i]-shift)/cell) for i in (0, 1))
            if outside or any(box.lo[i] > area.hi[i] or box.hi[i] < area.lo[i] for i in range(3)):
                raise ValueError(f"Remote asset zone=({x},{y}) instance={instance.id} "
                                 f"path={paths[shape][key]} bytes={asset.size_bytes}")
        events[x][y, top, shape] += 1
        events[right+1][y, top, shape] -= 1

    for xs, active in spans(events):
        lines = defaultdict(Counter)
        for (y, top, shape), count in active.items():
            lines[y][shape] += count
            lines[top+1][shape] -= count
        for ys, counts in spans(lines):
            yield xs, ys, counts


def audit(source, rows, cell_cm, shift_cm, budget_bytes, report):
    """Charge shared assets once per zone for admission and once per world for ownership."""
    require(type(budget_bytes) is int and budget_bytes > 0, "Invalid zone budget")
    assets, paths = dependencies(source)
    shapes = {s.id: s for s in source.shapes}
    owners = {}
    with ExitStack() as stack:
        if report is not None:
            report.mkdir(parents=True, exist_ok=True)

            def writer(file, fields):
                stream = stack.enter_context((report/file).open("x", newline="", encoding="utf8"))
                table = DictWriter(stream, fields.split())
                table.writeheader()
                return table

            zones = writer("regions.csv", "x y cell_cm shift_cm components contact_triangles mesh_bytes "
                           "texture_bytes material_bytes contact_bytes geometry_bytes total_bytes "
                           "budget_bytes owned_asset_bytes shapes roots")
            references = writer("dependencies.csv", "x y asset kind size_bytes owner_x owner_y hard path")

        for xs, ys, counts in regions(rows, assets, paths, cell_cm, shift_cm):
            geometry = faces = 0
            needed = {}
            for name in sorted(counts):
                shape = shapes[name]
                g = shape.part.geometry
                geometry += counts[name] * (8*len(g.xyz_cm) + 4*len(g.indices))
                if shape.layer in CONTACT:
                    faces += counts[name] * (len(g.indices)//3)
                for key, path in paths[name].items():
                    needed.setdefault(key, path)
            cost = dict.fromkeys((kind+"_bytes" for kind in KINDS), 0)
            for key in needed:
                a = assets[key]
                cost[a.kind+"_bytes"] += a.size_bytes
            total = sum(cost.values()) + geometry
            if total > budget_bytes:
                largest = max(needed, key=lambda k: assets[k].size_bytes, default=None)
                raise ValueError(f"Zone budget exceeded zone=({xs.start},{ys.start}) bytes={total} "
                                 f"budget={budget_bytes} geometry={geometry} components={counts.total()} "
                                 f"path={needed.get(largest, min(counts))}")
            if report is None:
                continue
            roots = "|".join(f"{s} -> {k}" for s in sorted(counts) for k in sorted(shapes[s].assets))
            names = "|".join(f"{s}={counts[s]}" for s in sorted(counts))
            for x in xs:
                for y in ys:
                    owned = 0
                    for key in sorted(needed):
                        ox, oy = owners.setdefault(key, (x, y))
                        a = assets[key]
                        if (ox, oy) == (x, y):
                            owned += a.size_bytes
                        references.writerow(dict(x=x, y=y, asset=key, kind=a.kind, size_bytes=a.size_bytes,
                                                owner_x=ox, owner_y=oy, hard="|".join(sorted(a.hard)),
                                                path=needed[key]))
                    zones.writerow(dict(x=x, y=y, cell_cm=cell_cm, shift_cm=shift_cm, components=counts.total(),
                                        contact_triangles=faces, **cost, geometry_bytes=geometry, total_bytes=total,
                                        budget_bytes=budget_bytes, owned_asset_bytes=owned, shapes=names, roots=roots))
