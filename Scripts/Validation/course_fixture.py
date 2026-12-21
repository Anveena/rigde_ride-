"""Independent G26 inputs. See CourseFixture.h for matching collision surfaces."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]/"Build")]
from course_space import compile_space, pb, require, serialize
from course_tracks import make_tracks


def point(x, y, z=0):
    return pb.Point(x=x, y=y, z=z)


def box(lo, hi):
    return pb.Box(lo=point(*lo), hi=point(*hi))


def sample():
    s = pb.Space(major=1, revision=26001)
    layout = s.layout
    layout.start.CopyFrom(box((-1100, -800, -50), (0, 800, 50)))
    driver = pb.Driver(race=78001)
    for i in range(16):
        layout.grid.add(seat=i+1, feet=point(-950+300*(i//4), -600+400*(i%4)), yaw_deg=0)
        c = driver.controls.add(player=2017+17*(15-i), equipment=9711+i, generation=3+i%2, seat=i+1)
        for seq, (step, action, value) in enumerate([(1, 6, 1), (2, 0, (i-7.5)/16), (5, 0, 0), (5, 6, 0)], 1):
            t = (step-.5)/120
            c.events.add(sequence=seq, captured=t, logical=t, consumed_step=step, action=action, value=value)
    layout.finishes.add(center=point(10000, 0, 150), normal=point(1, 0), width_cm=1600, height_cm=400)
    graph = layout.graph
    graph.origin, graph.terminal = 1, 9
    for i, xyz in enumerate([(0, 0), (2000, 0), (4000, 0), (6000, 0), (4000, 0, 320),
                             (6000, 0, 320), (5000, 1800), (8000, 0), (10000, 0)], 1):
        graph.nodes.add(id=i, point=point(*xyz), level=2 if i in (5, 6) else 1)
    for i, (a, b) in enumerate([(1, 2), (2, 3), (3, 4), (4, 8), (2, 5), (5, 6),
                                (6, 8), (2, 7), (7, 8), (8, 9)], 1):
        graph.edges.add(id=i, source=a, target=b, width_cm=600 if i in (5, 6, 7) else 480,
                        connector=i in (5, 7))
    layout.zones.add(id=101, kind=pb.Zone.TAKEOFF, bounds=box((3700, -300, 250), (4000, 300, 370)))
    layout.zones.add(id=102, kind=pb.Zone.LANDING, bounds=box((6000, -300, 210), (6500, 300, 370)))
    layout.zones.add(id=103, kind=pb.Zone.RESTRICTED, bounds=box((3800, -1600, -10), (4300, -1200, 200)))
    for i, xyz in enumerate([(5000, 0), (5000, 0, 320), (5500, 0), (4000, -1400), (-700, 0)], 1):
        layout.recovery.add(id=i, feet=point(*xyz))
    return s, driver


def build(folder):
    folder.mkdir(parents=True)
    source, driver = sample()
    data = compile_space(source)
    reordered = deepcopy(source)
    layout = reordered.layout
    for rows in (layout.grid, layout.graph.edges, layout.graph.nodes, layout.zones, layout.recovery):
        rows.reverse()
    require(compile_space(reordered) == data, "order dependence")
    layout.ClearField("graph")
    require(not pb.Space.FromString(compile_space(reordered)).layout.HasField("graph"), "optional graph")
    reordered.ClearField("layout")
    require(not pb.Space.FromString(compile_space(reordered)).HasField("layout"), "free terrain")
    def excessive_turns(layout):
        for i in range(2048):
            e = layout.graph.edges.add()
            e.CopyFrom(source.layout.graph.edges[i % 2])
            e.id = 11+i

    rejected = []
    for label, change in [
        ("duplicate finish", lambda l: l.finishes.append(source.layout.finishes[0])),
        ("missing finish", lambda l: l.ClearField("finishes")),
        ("zero normal", lambda l: setattr(l.finishes[0].normal, "x", 0)),
        ("cross level", lambda l: setattr(l.graph.edges[4], "connector", False)),
        ("bad reference", lambda l: setattr(l.graph.edges[1], "target", 88)),
        ("disconnected", lambda l: l.graph.edges.pop()),
        ("duplicate key", lambda l: setattr(l.graph.nodes[0], "id", 2)),
        ("grid overlap", lambda l: l.grid[0].feet.CopyFrom(l.grid[1].feet)),
        ("outside start", lambda l: setattr(l.grid[0].feet, "x", 1)),
        ("nonfinite", lambda l: setattr(l.grid[0], "yaw_deg", float("nan"))),
        ("negative width", lambda l: setattr(l.graph.edges[0], "width_cm", -1)),
        ("turn budget", excessive_turns),
    ]:
        damaged = deepcopy(source)
        change(damaged.layout)
        try:
            compile_space(damaged)
        except ValueError as error:
            rejected.append(f"{label}: {error}")
        else:
            raise AssertionError(label)
    (folder/"rejected.txt").write_text("\n".join(rejected), encoding="utf8")
    replay, expected = make_tracks(source, driver)
    for name, msg in (("space", source), ("controls", driver), ("replay", replay), ("expected", expected)):
        path = folder/(name+".pb")
        path.write_bytes(data if name == "space" else serialize(msg))
        require(type(msg).FromString(path.read_bytes()) == msg, name)
    return source, driver, replay, expected


if __name__ == "__main__":
    build(Path(sys.argv[1]))
