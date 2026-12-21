"""G26: compare both native assembly orders with independent route and passage facts."""
from math import atan2, dist, hypot, isclose
from pathlib import Path
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
import course_fixture
from course_space import pb, require, xyz, contains
from perf_windows import Monitor


def close(a, b):
    return isclose(float(a), b, abs_tol=1e-7, rel_tol=1e-11)


def verify_graph(graph, rows):
    nodes = {n.id: xyz(n.point) for n in graph.nodes}
    levels = {n.id: n.level for n in graph.nodes}
    links = {e.id: e for e in graph.edges}
    vectors = {i: tuple(b-a for a, b in zip(nodes[e.source], nodes[e.target])) for i, e in links.items()}
    # Enumerate all simple paths, independent of the native reverse Dijkstra.
    def paths(node, seen):
        if node == graph.terminal:
            yield 0
        for i, e in links.items():
            if e.source == node and e.target not in seen:
                for suffix in paths(e.target, seen | {e.target}):
                    yield hypot(*vectors[i]) + suffix

    remaining = {i: min(paths(i, {i})) for i in nodes}
    turns = []
    for i, edge in links.items():
        for j in [k for k, e in links.items() if e.source == edge.target] or [0]:
            curvature = 0.
            if j:
                a, b, _ = vectors[i]
                c, d, _ = vectors[j]
                curvature = atan2(a*d-b*c, a*c+b*d)/((hypot(a, b)+hypot(c, d))/2)
            turns.append((i, edge.source, edge.target, levels[edge.source], levels[edge.target],
                          hypot(*vectors[i]), remaining[edge.target], j, curvature))
    for row, target in zip(rows, turns, strict=True):
        require(all(close(a, b) for a, b in zip(row.values(), target, strict=True)), (row, target))
    return nodes, remaining


def verify_samples(space, replay, rows, nodes, remaining):
    layout = space.layout
    edges = [(e, nodes[e.source], nodes[e.target], dist(nodes[e.source], nodes[e.target])) for e in layout.graph.edges]
    actual = {}
    for row in rows:
        key = int(row["player"]), int(row["step"])
        require(key not in actual, key)
        actual[key] = row
    require(len(actual) == 9616, len(actual))
    coverage = set()
    for track in replay.tracks:
        for sample in track.samples:
            key = track.player, sample.step
            row = actual[key]
            p = xyz(sample.point)
            # Exhaust every edge. Ties at a shared endpoint go to the lower ID.
            candidates = []
            for e, a, b, length in edges:
                v = tuple(y-x for x, y in zip(a, b))
                t = min(1., max(0., sum((x-y)*d for x, y, d in zip(p, a, v))/sum(d*d for d in v)))
                foot = tuple(x+t*d for x, d in zip(a, v))
                if abs(p[2]-foot[2]) <= 90 and dist(p[:2], foot[:2]) <= e.width_cm/2:
                    candidates.append((dist(p, foot), e.id, t, length, v, e))
            target = (0,)*8
            if candidates:
                _, i, t, length, v, e = min(candidates)
                target = (i, t*length, (1-t)*length+remaining[e.target], *(d/length for d in v),
                          v[2]/hypot(*v[:2]), e.width_cm)
            got = [row[k] for k in ("edge", "along", "remaining", "dx", "dy", "dz", "grade", "width")]
            require(all(close(x, y) for x, y in zip(got, target, strict=True)), (key, p, got, target))
            zones = [z.id for z in layout.zones if contains(z.bounds, sample.point)]
            require(int(row["zone"]) == next(iter(zones), 0) and
                    int(row["start"]) == contains(layout.start, sample.point), (key, row))
            coverage.update(zones)
    require(coverage == {101, 102, 103}, coverage)
    for seat, step, edge in [(1, 240, 3), (2, 240, 6), (3, 200, 8), (4, 240, 0), (5, 200, 0), (5, 340, 4)]:
        row = actual[replay.tracks[seat-1].player, step]
        require(int(row["edge"]) == edge, row)
        if seat == 1:
            require(row["material"] == "Natural" and row["id"] == "0" and row["groundZ"] == "0" and
                    row["obstacle"] == "20", row)
        if seat == 2:
            require(row["material"] == "Wood" and row["id"] == "10" and row["part"] == "2" and
                    close(row["groundZ"], 320) and row["obstacle"] == "0", row)
    for step, part, grade in [(180, "1", .16), (300, "3", -.16)]:
        row = actual[replay.tracks[1].player, step]
        require(row["material"] == "Earth" and row["part"] == part and close(row["grade"], grade) and
                close(row["groundZ"], 240), row)
    return actual


def check_controls(driver, log):
    rows = []
    for line in log.splitlines():
        marker = "LogTemp: Display: CourseInput "
        if marker in line:
            rows.append(dict(field.split("=", 1) for field in line.split(marker, 1)[1].split()))
    expected = []
    for race, roster in [(driver.race, driver.controls), (driver.race+1, reversed(driver.controls))]:
        for c in roster:
            for event in c.events:
                expected.append(dict(race=race, player=c.player, generation=c.generation, seat=c.seat,
                                     seq=event.sequence, step=event.consumed_step, logical=event.logical,
                                     captured=event.captured, action=event.action, value=event.value))
    require(len(rows) == len(expected) == 128, "incomplete controls")
    for row, target in zip(rows, expected, strict=True):
        require(row.keys() == target.keys() and
                all(type(value)(row[key]) == value for key, value in target.items()), (row, target))
    print("PASS two sessions, 128 consumed controls")


def verify(report, export=False):
    source = report/"Input"
    folder = report/"Run/Saved/Temp/Course"
    log = (report/"Run/game.log").read_text(encoding="utf-8-sig")
    for name in ("space.pb", "controls.pb", "replay.pb"):
        require((folder/name).read_bytes() == (source/name).read_bytes(), "changed input "+name)
    driver = pb.Driver.FromString((source/"controls.pb").read_bytes())
    check_controls(driver, log)
    space = pb.Space.FromString((source/"space.pb").read_bytes())
    replay = pb.Replay.FromString((source/"replay.pb").read_bytes())
    expected = pb.Crossings.FromString((source/"expected.pb").read_bytes())
    before = None
    for mode in ("forward", "reverse"):
        result = pb.Crossings.FromString((folder/(mode+".pb")).read_bytes())
        result.events.sort(key=lambda e: (e.step, e.player))
        require(result.race == expected.race and result.revision == expected.revision, "binding")
        rows = []
        for e, ref in zip(result.events, expected.events, strict=True):
            require(e == ref, (e, ref))
            rows.append(dict(race=result.race, player=e.player, generation=e.generation, step=e.step,
                             fraction=e.fraction, direction=e.direction, inside=e.inside, x=e.point.x,
                             y=e.point.y, z=e.point.z))
        require(len(rows) == 18, "crossing count")
        if export:
            base.write_table(report/(mode+"-events.csv"), rows)
        else:
            require(base.read_table(report/(mode+"-events.csv")) ==
                    [{k: str(v) for k, v in row.items()} for row in rows], "event table "+mode)
        nodes, remaining = verify_graph(space.layout.graph, base.read_table(folder/(mode+"-graph.csv")))
        facts = verify_samples(space, replay, base.read_table(folder/(mode+".csv")), nodes, remaining)
        require(before is None or before == facts, "reordered facts")
        before = facts
        print("PASS", mode, "9616 samples, 18 plane arrivals, 10 edges")


def run(package, report):
    report.mkdir(parents=True)
    info = base.check_build(package, report, "candidate")
    source, dest = report/"Input", report/"Run"
    space, driver, _, _ = course_fixture.build(source)

    def launch(*args, **kwargs):
        folder = dest/"Saved/Temp/Course"
        folder.mkdir(parents=True)
        for name in ("space.pb", "controls.pb", "replay.pb"):
            shutil.copyfile(source/name, folder/name)
        return Monitor(dest)(*args, **kwargs)

    names = ["RidgeRide.Course.Geometry", "RidgeRide.Course.Controls"]
    log = base.run(package, dest, ["--scene", "CollisionLab", "--quick_start", "1", "--mode", "free",
        "-ExecCmds=Automation RunTests "+"+".join(names)+";Quit", "-TestExit=Automation Test Queue Empty"],
        runner=launch)
    require("RidgeReady scene=CollisionLab" in log, "world not ready")
    for name in names:
        require(len(re.findall(r"Result=\{Success\}.*Path=\{"+re.escape(name)+r"\}", log)) == 1, name)
    require(log.count("LogTemp: Display: CourseInput race=") == 128 and
            f"CourseControls race={driver.race} seats=16 passes=2 steps=6 events=64" in log, "controls")
    require(log.count("LogTemp: Display: CourseReject case=") == 11, "native rejections")
    traces = re.findall(r"CourseGeometry reverse=(\d) world=(\d+) revision=(\d+) digest=(\w+) samples=9616", log)
    require([t[0] for t in traces] == ["0", "1"] and traces[0][1:] == traces[1][1:] and
            int(traces[0][2]) == space.revision, traces)
    verify(report, export=True)
    print("PASS", info["Version"], "controls, geometry, negative cases", traces)


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        verify(Path(sys.argv[2]).resolve())
    else:
        run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
