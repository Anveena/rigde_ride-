"""PERF-02 accounting, non-blocking launch, unavailable counters and exit codes."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from perf_environment import exclusive, freeze, win
from perf_rules import read, save, summarize, replay
from perf_placement import windows
from perf_focus import check_command
from perf_dispatch_windows import verify
from perf_dispatch import check_counters
from perf_dispatch_impact import pair


def shadow_checks(check, rejects):
    import struct
    from perf_shadow import decode, summarize, SPLITS, commands

    args = struct.pack("<10I",3564,2,0,0,0,1188,1,0,0,0)
    offsets = struct.pack("<II",0,9000)
    ids = bytearray(18000*4)
    struct.pack_into("<II", ids, 0, 0x1000001, 2)
    struct.pack_into("<I", ids, 9000*4, 3)
    check("shadow flags and offsets",decode(args,offsets,ids)==({1,2},{3}),True)
    rejects("shadow partial indirect",lambda: decode(args[:-1],offsets,ids))
    rejects("shadow incomplete ids",lambda: decode(args,offsets,ids[:-4]))
    rejects("shadow offsets",lambda: decode(args,struct.pack("<II",0,8999),ids))
    rejects("shadow ambiguous section",lambda: decode(args[:20]*2,offsets,ids))
    for name, value in (("duplicate",1),("overlap",3),("other view",0x10000002)):
        struct.pack_into("<I", ids, 4, value)
        rejects("shadow "+name,lambda: decode(args,offsets,ids))
    views = dict.fromkeys(SPLITS,({1},{2}))
    views.update(base=({1},set()),depth=({1},set()))
    rows = summarize(views,{"split2"},"test",170,160)
    check("shadow separate cascades",sum(r["instances"] for r in rows[2:]),8)
    check("shadow outside view retained",rows[2]["outside_main"],1)
    check("shadow cross-split count",rows[3]["earlier_splits"],2)
    check("shadow copy plus redraw",rows[4]["triangles"],1584)
    check("batched control unchanged",commands(Path("Control"),False,False),[])
    check("batched single variable",commands(Path("Cache"),True,False),["-csvExecCmds=15:r.Shadow.CSMCaching 1"])


def gpu_checks(check, rejects):
    from perf_display_passes import align, REQUIRED, RADIUS
    rows = [dict.fromkeys(REQUIRED, 1.) for _ in range(2*RADIUS+3)]
    window = [dict(draw=RADIUS+i, game_ms="1", render_ms="1", gpu_ms="1") for i in range(3)]
    def match():
        return align(rows, window)

    check("GPU exact window", len(match()), 3)
    rejects("GPU incomplete margin", lambda: align(rows[:-1], window))
    rejects("GPU dropped frame", lambda: align(rows, window[::2]))
    for key, value in (("GameThreadTime", 1.01), ("RenderThreadTime", 1.01),
                       ("GPU/ShadowDepths", float("nan")), ("GPU/Basepass", -1.),
                       ("GPU/Prepass", 0.), ("RHI/DrawCalls", 1.5), ("GPUTime", 0.)):
        with patch.dict(rows[RADIUS+1], {key:value}):
            rejects("GPU invalid "+key, match)
    with patch.dict(rows[RADIUS+1]):
        del rows[RADIUS+1]["GPU/ShadowDepths"]
        rejects("GPU missing pass", match)
    with patch.dict(window[1], gpu_ms="0"):
        rejects("GPU missing consumer", match)


def boundary_checks(check, rejects):
    from perf_boundary import FRAMES, SLOTS, position, verify, paired

    machine = dict(frequency=1000000, processors=[{}])
    timed = [dict(begin_ticks=1,duration_ticks=1, support=232, hits=40, misses=192,
                  candidates=1, triangles=0) for _ in range(480)]
    for start, count, queries in ((0,120,21593),(120,360,89640)):
        q, extra = divmod(queries,count)
        for i in range(count):
            timed[start+i].update(support=q+(i<extra),misses=q+(i<extra)-40)
    for reverse in (False,True):
        rows = []
        for i in range(FRAMES*SLOTS):
            update, group, label, slot, step = position(i,reverse)
            t = timed[step-1]
            rows.append({"pass":update, "frame":200+update, "group":group, "variant":label, "slot":slot,
                         "step":step, "begin":10+3*i, "ticks":1, "cycles":3000, "cpu":0, "end_cpu":0,
                         "calls":t["support"], "hits":40, "misses":t["misses"], "candidates":1, "triangles":0})
        name = "reverse" if reverse else "forward"
        def read_trials():
            return list(verify(rows,timed,machine,1,reverse))
        samples = read_trials()
        check(name+" first pair", (samples[0]["step"],samples[4]["step"]), (477,1) if reverse else (1,5))
        check(name+" coverage",len(list(paired(samples))),3360)
        for field in ("frame","pass","group","variant","slot","step","calls","misses","cpu"):
            rows[8][field] += 1
            rejects(name+" trial "+field, read_trials)
            rows[8][field] -= 1
        for field in ("begin","cycles","ticks"):
            old = rows[8][field]
            rows[8][field] = 0
            rejects(name+" invalid "+field, read_trials)
            rows[8][field] = old
        rows[8]["candidates"] = 0
        rejects(name+" changed candidates", read_trials)
        rows.pop()
        rejects(name+" truncated trials", read_trials)


def phase_checks(check, rejects):
    from collections import Counter
    from perf_phase import check_arguments, frame_slots, schedule

    original = r"O:\x\Scale\RidgeRide.exe --fps_limit 0 --replay Old\input-1.csv"
    trial = r"O:\y\Probe\RidgeRide.exe --fps_limit 0 --replay New\input-1.csv"
    check_arguments(trial, original, "New", "Old")
    rejects("phase command changed", lambda: check_arguments(trial+" --extra", original, "New", "Old"))
    for view in ("low1", "low2"):
        order = schedule(view)
        pairs = Counter((a,b) for row in order for a,b in zip(row, row[1:]))
        check(view+" balanced transitions", (len(pairs), sorted(set(pairs.values()))), (20, [2]))
        check(view+" position balance", all(len(set(col)) == 5 and set(Counter(col).values()) == {2}
                                            for col in zip(*order)), True)
    all_slots = []
    for shift in range(4):
        seq = list(range(0,121,4)) + list(range(124-shift,480,4))
        frames = [dict(step=k, draw_ms=1+k) for k in seq]
        slots = frame_slots(frames, str(shift))
        check(f"phase {shift} coverage", (len(slots),slots[176]), (480,1+shift))
        all_slots.append(slots)
        rejects(f"phase {shift} missing draw", lambda: frame_slots(frames[:-1], str(shift)))
        rejects(f"phase {shift} wrong position", lambda: frame_slots(frames, str((shift+1)%4)))
    check("complete rotations", all(sorted(row) == [1,2,3,4] for row in list(zip(*all_slots))[123:]), True)
    rejects("shifted control", lambda: frame_slots(frames, "C"))





def dispatch_checks(check, rejects):
    # One timer tick per microsecond. Every measured step is nested inside both reads.
    run = dict(logical_processors=2, launch=0, exit=1)
    machine = dict(frequency=1_000_000, processors=[{}, {}])
    steps, counters, windows = [], [], []
    for i in range(1, 609):
        t = 120*i
        windows.append(dict(index=i, thread=11, cpu=0, end_cpu=0, outer_start=t, before_read=t+1,
                            start=t+2, stop=t+104, after_read=t+105, outer_stop=t+106,
                            cycle_start=1000*i, cycle_stop=1000*i+900, switch_start=0, switch_stop=0,
                            dpc_before=11, dpc_after=12))
        if i <= 480:
            steps.append(dict(step=str(i), us="100", first_cpu=0, last_cpu=0,
                              begin_ticks=t+3, duration_ticks=100))
            counters.append(dict(step=str(i), thread="11", cpu=0, end_cpu=0, thread_cycles=900,
                                 switches=0, gap_switches=0, dpc_queued=1, qpc_us=102, outer_us=106))

    def replay_windows(rows):
        return verify("00-probe", run, machine, steps, counters, rows)

    steps[3]["last_cpu"] = 1
    measured, blank = replay_windows(windows)
    check("dispatch rows", (len(measured), len(blank)), (480, 128))
    check("exact budget", measured[0]["slow"], 0)
    check("queued on one CPU", measured[0]["group"], "queued")
    check("inner CPU differs", measured[3]["group"], "switch_or_move")
    irq = [dict(w, interrupt_before=(i-1) % 2**32, interrupt_after=i)
           for i, w in enumerate(windows)]
    records = [dict(r, interrupts=1) for r in counters]

    def replay_irq(rows):
        return verify("00-probe", run, machine, steps, records, rows, True)

    events, blanks = replay_irq(irq)
    check("interrupt rollover and empty pairs", (events[0]["interrupts"], blanks[-1]["interrupts"]), (1, 1))
    rejects("unexpected interrupts", lambda: replay_windows(irq))
    rejects("missing interrupts", lambda: replay_irq(windows))
    for index, field, value in [(0,"interrupt_after",2), (1,"interrupt_before",2**32),
                                (481,"interrupt_before",479), (607,"interrupt_after",0)]:
        copy = irq.copy()
        copy[index] = dict(copy[index], **{field:value})
        rejects(f"interrupt {index} {field}", lambda: replay_irq(copy))
    raw = dict(before=[1,2], perfos=[2,3], after=[3,4])
    check("original calibration", check_counters(raw), 2)
    check("interrupt calibration", check_counters(dict(raw, interrupts=raw), True), 2)
    rejects("uncalibrated interrupts", lambda: check_counters(raw, True))
    rejects("interrupt cpu mismatch", lambda: check_counters(dict(raw, interrupts=dict(raw, perfos=[1])), True))
    rejects("interrupt out of bounds", lambda: check_counters(dict(raw, interrupts=dict(raw, perfos=[2,5])), True))
    # Scale endpoints can change even when both probe CPU reads agree.
    work = dict(support=3, candidates=0, triangles=0, hits=1, misses=2, malloc=0,
                realloc=0, free=0, parse=0, mesh=0)
    points = [dict(r, **work) for r in steps]
    points[120]["last_cpu"] = 1
    windows_text = [{k:str(v) for k,v in dict(w, **r).items()} for w,r in zip(measured,points)]
    runs = {"00-"+name:dict(p95_us=100, budget_us=100, over=0) for name in ("probe","control")}

    def compare(control):
        return pair("00", control, points, windows_text, blank, runs)

    hot, summary = compare(points)
    check("paired full hot range", (len(hot), hot[0]["step"], hot[-1]["step"]), (360,121,480))
    check("observer endpoint change", (summary["outer_cpu_change"], summary["four_cpu_change"]), (0,1))
    rejects("truncated original", lambda: compare(points[:-1]))
    rejects("different paired work", lambda: compare(points[:-1]+[dict(points[-1], support=0)]))
    saved = blank[-1]["sample"]
    blank[-1]["sample"] = 1
    rejects("empty pair reordered", lambda: compare(points))
    blank[-1]["sample"] = saved
    windows_text[120]["key"] = "01-probe"
    rejects("wrong paired launch", lambda: compare(points))
    windows_text[120]["key"] = "00-probe"
    runs["00-control"]["over"] = 1
    rejects("changed original verdict", lambda: compare(points))
    rejects("missing empty pair", lambda: replay_windows(windows[:-1]))
    for index, key, value in [(0,"thread",7), (1,"index",9), (2,"cpu",2), (1,"start",244),
                              (1,"stop",342), (0,"outer_start",121), (2,"cycle_stop",3999),
                              (3,"switch_start",9), (4,"dpc_after",11), (480,"cycle_stop",2**64),
                              (607,"before_read",0)]:
        changed = windows.copy()
        changed[index] = dict(changed[index], **{key:value})
        rejects("dispatch "+key, lambda: replay_windows(changed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path)
    args = parser.parse_args()
    root = args.report.resolve()
    config = freeze(root)
    results = []

    def check(name, actual, expected):
        results.append(dict(case=name,actual=actual,expected=expected,passed=actual==expected))

    # Two processes of one app. A second app peaks at another time.
    rows = [dict(start=0,end=1,cpu=[["1@1","external","A.exe",10_000_000],
                                     ["2@2","external","a.EXE",5_000_000],
                                     ["3@3","game","game",10_000_000],
                                     ["4@4","collector","python",5_000_000]]),
            dict(start=1,end=4,cpu=[["5@5","external","B.exe",30_000_000],
                                     ["6@6","unknown","",10_000_000]])]
    totals = summarize(rows,4)
    check("whole machine weighted average",totals["external"]["mean_pct"],28.125)
    check("concurrent peak",totals["external"]["peak_pct"],37.5)
    check("combine app instances",totals["applications"][1],
          dict(image="A.exe",mean_pct=9.375,peak_pct=37.5))
    check("separate collector",totals["collector"]["mean_pct"],3.125)
    check("separate game",totals["game"]["mean_pct"],6.25)
    check("unknown",totals["unknown"]["mean_pct"],6.25)
    check("unavailable",summarize([],4)["external"]["mean_pct"],None)

    def rejects(name, action):
        try:
            action()
        except ValueError:
            check(name, True, True)
        else:
            check(name, False, True)

    dispatch_checks(check, rejects)
    boundary_checks(check, rejects)
    phase_checks(check, rejects)
    gpu_checks(check, rejects)
    shadow_checks(check, rejects)
    dest = root/"L1-dense-Solo-low2-0"
    dest.mkdir()
    command = f"test\\N\\RidgeRide.exe --quick_start 2 --p2_rider Rider01 --replay {root/'input-{seat}.csv'} -test"
    with patch.object(Path, "read_text", return_value=command) as source:
        check_command(dest, "N", "low2")
        for field, wrong in [("input-{seat}", "input-1"), ("--quick_start 2", "--quick_start 1"),
                             ("Rider01", "Rider02"), ("--replay", "--replay a --replay")]:
            source.return_value = command.replace(field, wrong)
            rejects(field, lambda: check_command(dest, "N", "low2"))

    machine = dict(frequency=10, processors=[{}]*4)
    save(dest/"run.json", dict(launch=0, exit=4, logical_processors=4, errors=[], returncode=0))
    save(dest/"cpu.json", totals)
    trace = dest/"trace.jsonl"
    trace.write_text("\n".join(map(json.dumps, rows)), encoding="utf8")
    steps = [dict(step=1, begin_ticks=8, duration_ticks=2), dict(step=2, begin_ticks=10, duration_ticks=1)]
    check("half-open intervals", [r["window_external_pct"] for r in windows(dest, machine, steps)], [37.5, 25.])
    both = [dict(step=1, begin_ticks=9, duration_ticks=2)]
    check("multi-interval coverage", list(windows(dest, machine, both))[0]["window_external_pct"], 28.125)
    rejects("clock outside run", lambda: list(windows(dest, machine, [dict(step=1, begin_ticks=39, duration_ticks=2)])))
    rejects("logical processors", lambda: list(windows(dest, dict(machine, processors=[{}]), steps)))
    shifted = [rows[0], dict(rows[1], start=2, end=5)]
    trace.write_text("\n".join(map(json.dumps, shifted)), encoding="utf8")
    rejects("gap with unchanged totals", lambda: list(windows(dest, machine, steps)))
    trace.write_text(json.dumps(rows[0]), encoding="utf8")
    rejects("truncated CPU data", lambda: list(windows(dest, machine, steps)))

    roots = {"1@10"}
    first = {1:("1@10",0,"game",0),2:("2@11",1,"child",0)}
    check("child",win.ownership(first,roots,9)[2],"game")
    check("exit",win.ownership({2:first[2]},roots,9)[2],"game")
    check("PID reuse",win.ownership({2:("2@20",1,"new",0)},roots,9)[2],"external")

    def run(name, script):
        dest = root/name
        dest.mkdir()
        monitor = win.Monitor(dest,config)
        proc = monitor([sys.executable,"-I","-B","-c",script],cwd=HERE,timeout=10,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        check(name+" replay",replay(dest)==read(dest/"cpu.json"),True)
        return proc.returncode,read(dest/"run.json")

    with exclusive(config["mutex_timeout_s"]):
        cmd = [sys.executable,"-I","-B",str(HERE/"perf_load.py")]
        with subprocess.Popen(cmd,creationflags=subprocess.CREATE_NO_WINDOW) as busy:
            key = win.process_id(busy)
            code,info = run("busy","import time; time.sleep(2)")
            check("background work does not block",code,0)
            check("work ends normally",busy.wait(timeout=5),0)
            lines = (root/"busy/trace.jsonl").read_text(encoding="utf8").splitlines()
            check("external CPU observed",any(p[0]==key and p[1]=="external" and p[3]>0
                                             for line in lines for p in json.loads(line)["cpu"]),True)
            check("no survivors",info["survivors"],[])
        with patch.object(win.Reader,"snapshot",side_effect=PermissionError("denied")):
            code,info = run("denied","pass")
            check("missing CPU never blocks",code,0)
            check("missing CPU recorded",bool(info["errors"]),True)
            check("no invented zero",read(root/"denied/cpu.json")["external"]["mean_pct"],None)
        code,info = run("failure","raise SystemExit(17)")
        check("preserve failure",code,17)
    save(root/"checks.json",results)
    failures = [row for row in results if not row["passed"]]
    print(len(results),"checks",failures)
    return int(bool(failures))


if __name__=="__main__":
    raise SystemExit(main())
