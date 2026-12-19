"""PERF-02 accounting, non-blocking launch, unavailable counters and exit codes."""
import argparse
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from perf_environment import exclusive, freeze, win
from perf_rules import read, save, summarize, replay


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
            import json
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
