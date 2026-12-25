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
