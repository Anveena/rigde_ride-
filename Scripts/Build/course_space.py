"""Compile optional course data. G20 support and clearance are checked when binding."""
from math import dist, hypot, isfinite
from collections import Counter

from world_messages import serialize, require
from World import course_pb2 as pb


def xyz(p):
    coords = (p.x, p.y, p.z)
    require(all(abs(x) <= 4_000_000 for x in coords), "point")
    return coords


def contains(bounds, point):
    return all(a <= x <= b for a, x, b in zip(xyz(bounds.lo), xyz(point), xyz(bounds.hi)))


def check_graph(graph, start, gate):
    nodes = {n.id: n for n in graph.nodes}
    require(graph.origin in nodes and graph.terminal in nodes and graph.origin != graph.terminal and
            contains(start, nodes[graph.origin].point), "graph endpoints")
    for n in nodes.values():
        require(n.level, "level")
        xyz(n.point)
    x, y, z = xyz(nodes[graph.terminal].point)
    nx, ny, _ = xyz(gate.normal)
    scale = hypot(nx, ny)
    x, y = x-gate.center.x, y-gate.center.y
    require(abs(x*nx+y*ny) <= 1e-6*scale and abs(x*ny-y*nx) <= gate.width_cm*scale/2
            and abs(z-gate.center.z) <= gate.height_cm/2, "terminal outside gate")
    links = {key: set() for key in nodes}
    back = {key: set() for key in nodes}
    degrees = Counter(edge.source for edge in graph.edges)
    require(sum(degrees[e.target] for e in graph.edges) <= 1_048_576, "turn count")
    for e in graph.edges:
        require(e.source in nodes and e.target in nodes and e.source != graph.terminal, "edge reference")
        a, b = nodes[e.source], nodes[e.target]
        dx, dy = b.point.x-a.point.x, b.point.y-a.point.y
        require(hypot(dx, dy) >= 1e-4 and 0 < e.width_cm <= 8_000_000 and
                (e.target != graph.terminal or dx*nx+dy*ny > 0), "edge direction or width")
        require(e.connector == (a.level != b.level) and
                (not e.connector or a.point.z != b.point.z), "level connector")
        links[e.source].add(e.target)
        back[e.target].add(e.source)

    for root, adjacent in ((graph.origin, links), (graph.terminal, back)):
        pending, seen = [root], {root}
        while pending:
            new = adjacent[pending.pop()] - seen
            seen.update(new)
            pending.extend(new)
        require(seen == nodes.keys(), "unreachable node")


def compile_space(source):
    require(source.IsInitialized() and source.major == 1 and source.revision, "space version")
    space = pb.Space()
    space.CopyFrom(source)
    require(space.ByteSize() <= 8*1024*1024, "space size")
    if not space.HasField("layout"):
        return serialize(space)
    layout = space.layout
    require(len(layout.finishes) == 1, "finish count")
    gate = layout.finishes[0]
    xyz(gate.center)
    nx, ny, nz = xyz(gate.normal)
    require(nz == 0 and hypot(nx, ny) >= 1e-4 and 0 < gate.width_cm <= 8_000_000
            and 0 < gate.height_cm <= 8_000_000, "finish bounds or normal")
    for box in (layout.start, *(z.bounds for z in layout.zones)):
        require(all(a < b for a, b in zip(xyz(box.lo), xyz(box.hi))), "bounds")
    for rows in (layout.graph.nodes, layout.graph.edges, layout.zones, layout.recovery):
        rows.sort(key=lambda item: item.id)
        require(all(row.id for row in rows) and len({row.id for row in rows}) == len(rows), "stable id")
    for item in layout.recovery:
        xyz(item.feet)
    layout.grid.sort(key=lambda item: item.seat)
    require(1 <= len(layout.grid) <= 16, "grid size")
    for i, row in enumerate(layout.grid):
        require(row.seat == i+1 and isfinite(row.yaw_deg) and contains(layout.start, row.feet) and
                all(dist(xyz(other.feet)[:2], xyz(row.feet)[:2]) >= 90 for other in layout.grid[:i]) and
                not any(z.kind == pb.Zone.RESTRICTED and contains(z.bounds, row.feet) for z in layout.zones),
                "grid placement")
    if layout.HasField("graph"):
        check_graph(layout.graph, layout.start, gate)
    data = serialize(space)
    require(pb.Space.FromString(data) == space, "course readback")
    return data
