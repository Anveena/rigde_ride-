"""Recompute G22 contact, rewind, page and snapshot evidence from the eight matrix runs."""
from hashlib import sha256
from pathlib import Path
import re

from test_world_baseline import read_table, write_table, require
from test_world_capacity import stable
from Snapshot.ride_snapshot_pb2 import Snapshot


def _cold(section, label, reverse, independent):
    # The first worker holds both arrivals before publishing their union.
    first = section.split("StreamQueue publish", 1)[0]
    arrivals = [tuple(map(int, a)) for a in re.findall(
        r"StreamArrival order=(\d+) seat=(\d+) newPages=(\d+) held=(\d+)", first)]
    seats = [1] if label.endswith("/Solo") else ([2, 1] if reverse else [1, 2])
    require([(i, seat) for i, seat, _, _ in arrivals] == list(enumerate(seats, 1)), label+" arrival order")
    held = 0
    for _, _, added, total in arrivals:
        held += added
        require(held == total and held > 0, label+" page union")
    if independent and label.endswith(("/Separate", "/Spread")):
        require(all(a[2] > 0 for a in arrivals), label+" missing seat-exclusive pages")
    if label.endswith("/Shared"):
        require(arrivals[1][2] == 0, label+" overlapping seats did not reuse pages")
    layers = [tuple(map(int, r)) for r in re.findall(
        r"StreamLayer ticket=1 layer=(\d+) read=(\d+) pages=(\d+)", first)]
    require([r[0] for r in layers] == list(range(9)) and
            re.findall(r"StreamReady ticket=1 .*? shared=(\d+)", first) == ["0"], label+" decoded cache not cold")
    pages = sum(r[2] for r in layers)
    require(pages >= held+layers[0][2] and layers[0][2] > 0, label+" missing page reads")
    return dict(first_seat=seats[0], first_pages=arrivals[0][2],
                second_pages=arrivals[1][2] if len(seats)==2 else 0, held=held,
                cold_pages=pages, cold_bytes=sum(r[1] for r in layers))


def _bridge(section, label):
    facts = re.findall(r"MatrixBridge step=(\d+) index=(\d+) id=(\d+) part=(\d+) time=([\d.e+-]+)", section)
    # The two piers are hit simultaneously, with the lower stable part key first.
    order = [stable("Deck"), stable("Girder"), *sorted((stable("WestPier"), stable("EastPier")))]
    require([(int(s), int(i), int(key), int(part)) for s, i, key, part, _ in facts] ==
            [(s, i, stable("BridgeA"), part) for s in (1, 895) for i, part in enumerate(order)], label+" tie order")
    times = [float(row[-1]) for row in facts]
    require(times[:4] == times[4:] and times[0] < times[1] < times[2] == times[3], label+" tie time")
    return times[2]


def _motion(m, row, label):
    hit = m.contact
    require((m.position.x,m.position.y,m.position.z,m.b_grounded,m.recovery.phase!=0,
             m.takeoff_step,m.landing_step,m.crash_step,hit.step,hit.body.instance,hit.body.part) ==
            (float(row["x"]),float(row["y"]),float(row["z"]),bool(int(row["grounded"])),bool(int(row["down"])),
             *(int(row[k]) for k in ("takeoff","landing","crash","hit","id","part"))), label+" step "+row["step"])


def _snapshot(raw, route_number, count, tracks, inputs, label):
    pb = Snapshot.FromString(raw)
    f = pb.frame
    require(pb.IsInitialized() and f.step == 570 and f.world == 2201 and f.session == route_number and
            [r.seat for r in f.riders] == list(range(1, count+1)), label+" snapshot header")
    for rider in f.riders:
        seat = rider.seat
        require(len(rider.history) == 570 and rider.consumed_count == len(rider.pending) == 5 and
                rider.next_sequence == 11, label+" history or cursor")
        for step, frame in enumerate(rider.history):
            require(frame.step == step, label+" ring order")
            if step:
                _motion(frame.state.motion, tracks[seat, step], label)
        _motion(rider.previous_state.motion, tracks[seat, 569], label)
        _motion(rider.state.motion, tracks[seat, 570], label)
        suffix = [r for r in inputs if int(r["seat"]) == seat and int(r["step"]) > 570]
        require([(e.sequence,e.logical,e.captured,e.action,e.value,e.consumed_step) for e in rider.pending] ==
                [(int(r["sequence"]),float(r["time"]),float(r["time"]),int(r["action"]),float(r["value"]),0)
                 for r in suffix], label+" pending suffix")
    return sha256(raw).hexdigest()


def _history(rows, count, steps, label):
    tracks = {}
    slots = {}
    reused = []
    for row in rows:
        seat, step, slot = (int(row[k]) for k in ("seat", "step", "slot"))
        tracks[seat, step] = row
        if slot >= 0:
            key = row["id"], row["part"]
            if slot in slots:
                prev, old_step, old_seat = slots[slot]
                if key != prev:
                    require(old_step < step, label+" two objects in one slot at one step")
                    if key[0] != prev[0]:
                        reused.append(dict(run=label, slot=slot, old_step=old_step, old_seat=old_seat,
                                           old_id=prev[0], old_part=prev[1], new_step=step, new_seat=seat,
                                           new_id=key[0], new_part=key[1]))
            slots[slot] = key, step, seat
    require(len(rows) == len(tracks) == count*steps, label+" missing samples")
    for seat in range(1,count+1):
        for step in range(601,896):
            old = 600-2*(step-600)
            prev, now = tracks[seat, old], tracks[seat, step]
            where = f"{label} seat {seat} step {step} from {old}"
            require(now["rewind"] == "1" and all(now[k] == prev[k] for k in
                    ("x","y","z","kmh","vz","yaw","grounded","down","life","hit","id","part")), where)
            for key in ("takeoff", "landing", "crash"):
                stamp = int(prev[key])
                require(int(now[key]) == (stamp+step-old if stamp else 0), where+" "+key)
    return tracks, reused


def _reload(section, frames, tracks, count, label):
    for seat in range(1,count+1):
        for s in (1,570,895):
            row = tracks[seat,s]
            require((int(row["id"]),int(row["part"])) == (stable("BridgeA"),stable("Deck")) and
                    (int(row["slot"]) < -1 if s==570 else int(row["slot"]) >= 0), label+" deck identity")
    drop = next(r for r in frames if r["deck"] == "0" and 0 < int(r["step"]) < 570)
    load = next(r for r in frames if r["deck"] == "1" and 600 <= int(r["step"]) < 895)
    reads = re.findall(r"StreamLayer ticket="+load["ticket"]+r" layer=5 read=(\d+) pages=(\d+)", section)
    require(len(reads) == 1 and all(int(n)>0 for n in reads[0]), label+" object layer reload")
    return dict(unload_step=drop["step"], reload_step=load["step"], ticket=load["ticket"],
                object_bytes=reads[0][0], object_pages=reads[0][1])


def _process(dest, rosters, steps, hashes, independent):
    folder = dest/"Saved"
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    sections = re.split(r"(?=StreamArrival order=1 )", log)[1:]
    require(len(sections) == len(rosters), dest.name+" incomplete workers")
    data, inputs, frames = (read_table(folder/f"matrix-{key}.csv") for key in ("tracks","inputs","resources"))
    digest = sha256((folder/"matrix-inputs.csv").read_bytes()).hexdigest()
    require(hashes.setdefault("inputs", digest) == digest, dest.name+" input streams changed")
    # A contact can be in a different slot, or present only as a history
    # token, depending on the publication step. Compare every other field.
    trace = sha256()
    for row in data:
        trace.update((",".join(v for k,v in row.items() if k!="slot")+"\n").encode("ascii"))
    track_digest = trace.hexdigest()
    require(hashes.setdefault("tracks", track_digest) == track_digest, dest.name+" seat trajectories changed")
    results, reuse = [], []
    for number, (route, count) in enumerate(rosters.items(), 1):
        label = dest.name+"/"+route
        section, marker, _ = sections[number-1].partition("StreamMatrix route="+route+" ")
        require(marker, label+" missing completion")
        cold = _cold(section, label, dest.name.startswith("Reverse"), independent)
        tie = _bridge(section, label) if route=="Solo" else ""
        tracks, swaps = _history([r for r in data if r["route"]==route], count, steps, label)
        reuse.extend(swaps)
        checkpoint = ""
        if count <= 2:
            checkpoint = _snapshot((folder/f"matrix-{route}.pb").read_bytes(), number, count, tracks,
                                   [r for r in inputs if r["route"]==route], label)
            require(hashes.setdefault(route, checkpoint) == checkpoint, label+" cross-process snapshot changed")
        reload = dict(unload_step="", reload_step="", ticket="", object_bytes="", object_pages="")
        if route in ("Solo","Shared","Cluster"):
            reload = _reload(section, [r for r in frames if r["route"]==route], tracks, count, label)
        results.append(dict(run=label, **cold, **reload, pier_time=tie, rewind_samples=count*295,
                            slot_reuses=len(swaps), checkpoint_sha256=checkpoint, inputs_sha256=digest,
                            tracks_except_slot_sha256=track_digest))
    return results, reuse


def audit(source: Path, report: Path, independent: bool=False):
    from test_stream_matrix import CAPS, ORDERS, ROSTERS, STEPS
    hashes, results, swaps = {}, [], []
    for cap in CAPS:
        for order in ORDERS:
            folder = source/f"{order}{cap}"
            rows, reused = _process(folder if folder.is_dir() else source/order/folder.name, ROSTERS, STEPS, hashes, independent)
            results.extend(rows)
            swaps.extend(reused)
    report.mkdir(parents=True, exist_ok=True)
    write_table(report/"history.csv", results)
    require(swaps, "No contact slot was reused for a different instance in the matrix")
    write_table(report/"slot-reuse.csv", swaps)
    print(f"PASS history routes={len(results)} slot_reuses={len(swaps)} independent={independent}")
