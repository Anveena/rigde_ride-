"""RACE-03. Drop a locked target at the 55th committed step and resume the other 15."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_grid import launch, fixture, base, read, save, require
from Snapshot.ride_snapshot_pb2 import Snapshot


def audit(dest):
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    path = dest/"Saved/Temp/ObjectTrial"
    require(read(dest/"run.json")["returncode"] == 0 and "Path={RidgeGrid.Live.Departure}" in log and
            log.count("Result={Success}") == 1 and all((path/k).read_bytes() == b for k,b in fixture(False).items()),
            "departure launch or fixture")
    before, after = [Snapshot.FromString((path/file).read_bytes()).frame
                     for file in ("snapshot-27001.pb", "remaining.pb")]
    require(before.step == 55 and len(before.riders) == 16 and len(after.riders) == 15, "snapshot roster")
    gone = next(b for b in before.riders if b.seat == 16)
    owner = next(b for b in before.riders if b.seat == 15)
    require(owner.state.motion.toss.phase == 2 and owner.state.motion.toss.target_player == gone.player,
            "expected live toss")
    before.riders.remove(gone)
    history = 0
    for bike in before.riders:
        for state, step in [(bike.state, 55), (bike.previous_state, 54), *((h.state,h.step) for h in bike.history)]:
            toss = state.motion.toss
            if toss.target_player == gone.player and toss.target_generation == gone.generation and toss.phase in (1,2):
                toss.phase, toss.end_step = 6, step
                history += 1
    require(history > 2 and before == after, "other states changed or stale history")
    rows = base.read_table(path/"tracks.csv")
    require([(int(t["step"]), int(t["seat"])) for t in rows] ==
            [(step, seat) for step in range(1,101) for seat in range(1,17 if step <= 55 else 16)], "step coverage")
    require(all(t["toss"] == "6" for t in rows if t["seat"] == "15" and int(t["step"]) > 55) and
            not any(t["kind"] == "4" for t in base.read_table(path/"events.csv")), "late hit")
    return dict(world=before.world, departed=gone.player, owner=owner.player, retired=history, committed=100)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--package", type=Path)
    source.add_argument("--from-raw", type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    if args.package:
        pkg = args.package.resolve()
        base.check_build(pkg, out, "stream")
        launch(pkg, out/"Departure", "Departure", 2, 60)
    result = audit((args.from_raw or out)/"Departure")
    save(out/"result.json", result)
    print("PASS", result)


if __name__ == "__main__":
    main()
