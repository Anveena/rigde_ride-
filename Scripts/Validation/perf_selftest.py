"""G12 reproducible contract checks, attributed competition probes and paired overhead calibration."""
import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from perf_environment import (exclusive, fixtures, freeze, judge, now, one, paired, read,
                              save, win, Gate, CODES, base, Monitor)
from test_world_baseline import require


@contextmanager
def worker(kind, seconds, evidence):
    cmd = [sys.executable, "-I", "-B", str(HERE/"perf_load.py"), kind, str(seconds)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        try:
            require(proc.stdout.readline().strip()==b"READY", "worker init")
            evidence.update(kind=kind, duration=seconds, key=win.process_id(proc))

            def go():
                proc.stdin.write(b"GO\n")
                proc.stdin.flush()
            yield go
        finally:
            proc.stdin.close()
            evidence["returncode"] = proc.wait(timeout=10)
            evidence["stopped"] = proc.poll() is not None
            data = proc.stdout.readline()
            if data:
                evidence.update(json.loads(data))
    require(evidence["returncode"]==0 and evidence["stopped"], "worker cleanup")


def hit(events, evidence, suffix):
    return any(e["source"].startswith(evidence["key"]+"/") and e["rule"].startswith(evidence["kind"])
               and e["rule"].endswith(suffix) and e["start"] < evidence["end"]
               and e["end"] > evidence["start"] for e in events)


def contracts(report, config, pkg):
    results = []
    def check(label, actual, expected):
        results.append(dict(case=label,actual=actual,expected=expected,passed=actual==expected))

    duplicate = report/"duplicate"
    with exclusive(config["mutex_timeout_s"]):
        proc = subprocess.run([sys.executable, "-I", "-B", str(HERE/"perf_environment.py"),
                               str(duplicate), "--package", str(pkg)], timeout=20)
    check("second process mutex", [proc.returncode,read(duplicate/"result.json")["result"]],[2,"blocked"])
    check("no launch",list(duplicate.glob("attempt-*")),[])

    def row(i, role, pct):
        return dict(start=i*.1, end=(i+1)*.1, dt_ms=100, errors=[],
                    cpu=[["1@1",role,"test",pct]],gpu=[["1@1",role,"A","0","3D",pct]])

    for name, role, pct, patch, expected in (
            ("idle","external",0,{},0), ("game full","game",100,{},0),
            ("collector","collector",100,{},0), ("foreign","external",95,{},3),
            ("missing owner","unknown",95,{},4), ("gap","game",0,dict(dt_ms=250),4),
            ("permission","external",0,dict(errors=["Access denied"]),4),
            ("cook","external",0,dict(busy=[["6@5","UnrealEditor-Cmd.exe"]]),3),
            ("compiler","external",0,dict(busy=[["7@6","cl.exe"]]),3),
            ("independent engines","external",0,dict(gpu=[["1@1","external","A",str(i),"Copy",12]
                                                            for i in range(6)]),0)):
        gate = Gate(config)
        for i in range(20):
            ready = gate.sample(dict(row(i,role,pct),**patch))
        check(name,[CODES[gate.verdict()],ready],[expected,expected==0])
    gate = Gate(config)
    gate.sample(dict(row(0,"game",0),devices={"A":["0:3D","1:Copy"]}))
    gate.sample(dict(row(1,"game",0),devices={"A":["0:3D"]}))
    check("lost engine",CODES[gate.verdict()],4)
    for name, values, expected in (("split burst",[30,105,75,60],3),("single quantum",[30,45,60],0)):
        gate = Gate(config)
        for i,value in enumerate(values):
            gate.sample(dict(row(i,"external",value),gpu=[]))
        check(name,CODES[gate.verdict()],expected)
    gate = Gate(config)
    gate.sample(dict(row(0,"external",0),unassigned_cpu_pct=425))
    check("unassigned work",CODES[gate.verdict()],4)
    fault = report/"timeout"
    fault.mkdir()
    save(fault/"run.json",dict(preflight="timeout",diagnostic=False))
    (fault/"trace.jsonl").write_text(json.dumps(dict(row(0,"external",0),errors=["Access denied"]))+"\n")
    verdict = judge(fault,config)
    check("timeout with missing counter",[verdict["code"],verdict["environment"]],[2,"pending"])
    save(fault/"verdict.json",verdict)
    roots = {"1@10"}
    first = {1:("1@10",0,"game",0),2:("2@11",1,"child",0)}
    check("child",win.ownership(first,roots,9)[2],"game")
    check("exit",win.ownership({2:first[2]},roots,9)[2],"game")
    check("PID reuse",win.ownership({2:("2@20",1,"new",0)},roots,9)[2],"external")
    check("parent reuse",win.ownership({1:("1@21",0,"new",0),2:first[2]}, {"1@21"},9)[2],"external")
    for name, outcome, code, expected in (("retry","clean",0,2), ("exhaust","interference",4,3),
                                          ("crash","functional_failure",1,1)):
        folder = report/name
        folder.mkdir()
        calls = []
        def launch(slot, attempt, dest):
            calls.append(slot)
            return dict(result="interference" if slot=="a" and not attempt else outcome)
        group = paired(folder,config,["a","b"],launch)
        check(name,[group["code"],calls,group["history"][0]["eligible"]],
              [code,["a","b"]*expected,False])
    save(report/"checks.json",results)
    return all(r["passed"] for r in results)


def sensitivity(report, config):
    # Three onset phases. A detection must name the injected PID and overlap the actual interval.
    results = []
    for kind in ("cpu","gpu"):
        for ms in (50,100,200,300,650):
            for phase in (0,.033,.066):
                dest = report/f"{kind}-{ms}-{int(phase*1000)}"
                dest.mkdir()
                evidence = dict(phase=phase)
                probe = Monitor(dest,config)
                gate = Gate(config)
                with worker(kind, ms/1000, evidence) as go, (dest/"trace.jsonl").open("x",encoding="utf8") as probe.trace:
                    try:
                        probe.last = now()-1
                        probe.sample()
                        time.sleep(phase)
                        go()
                        until = now()+ms/1000+.21
                        while now() < until:
                            sample = probe.sample()
                            if sample:
                                gate.sample(sample)
                    finally:
                        if probe.reader:
                            probe.reader.close()
                detected = hit(gate.events,evidence,"")
                evidence.update(detected=detected, sustained=hit(gate.events,evidence,"sustained"))
                save(dest/"load.json",evidence)
                save(dest/"events.json",gate.events)
                results.append(evidence)
                print(kind,ms,phase,detected,flush=True)
    save(report/"sensitivity.json",results)
    return all(x["detected"] for x in results if x["duration"]>=.3)


def contest(report, pkg, config, diagnostic):
    results = []
    for kind in ("cpu","gpu"):
        for stage,seconds in (("before",2.2),("burst",.32),("sustained",1.1)):
            dest = report/f"{kind}-{stage}"
            evidence = dict(stage=stage)
            timer = None
            with worker(kind,seconds,evidence) as go:
                def inject(run):
                    nonlocal timer
                    timer = threading.Timer(3.6,go)
                    timer.start()
                if stage=="before":
                    go()
                try:
                    verdict = one(pkg,dest,"fixed",config,diagnostic,
                                  None if stage=="before" else inject)
                finally:
                    if timer:
                        timer.cancel()
                        timer.join()
            save(dest/"load.json",evidence)
            require(verdict==judge(dest,config),"replay mismatch")
            events = verdict["preflight" if stage=="before" else "events"]
            detected = hit(events,evidence,"sustained" if stage=="sustained" else "burst")
            expected = 5 if diagnostic else 0 if stage=="before" else 3
            ok = (detected and verdict["code"]==expected and verdict["timeline"].get("valid")
                  and not read(dest/"run.json").get("survivors")
                  and (stage=="before" or any(e.get("frames_1based") and
                       e["source"].startswith(evidence["key"]+"/") for e in events)))
            results.append(dict(case=dest.name,detected=detected,code=verdict["code"],expected=expected,
                                environment=verdict["environment"],passed=bool(ok)))
            if not diagnostic and verdict["code"] in (2,4):
                save(report/"contest.json",results)
                return verdict["code"]
    save(report/"contest.json",results)
    return (5 if diagnostic else 0) if all(r["passed"] for r in results) else 1


def overhead(report, pkg, config):
    rows = []
    for rep in range(6):
        for enabled in ([False,True] if rep%2==0 else [True,False]):
            dest = report/f"{rep}-{'on' if enabled else 'off'}"
            # All arms have the same strict preflight. Off arms never enter a comparison group.
            runner = Monitor(dest,config,enabled=enabled)
            opts = base.options(report,1)+["-LogCmds=LogRideBaseline Verbose","-seconds=5"]
            (report/"input-1.csv").write_text(base.INPUT,encoding="ascii")
            try:
                log = base.run(pkg,dest,opts,runner=runner)
                row,data = base.measure(dest,"real",1,rep,29,log)
            except Exception as exc:
                from perf_environment import Blocked
                if not isinstance(exc,Blocked):
                    runner.run["failure"] = repr(exc)
                save(dest/"run.json",runner.run)
                verdict = judge(dest,config)
                save(dest/"verdict.json",verdict)
                return verdict["code"]
            save(dest/"run.json",runner.run)
            verdict = judge(dest,config) if enabled else dict(result="off",code=5)
            save(dest/"verdict.json",verdict)
            samples = [json.loads(line) for line in (dest/"trace.jsonl").read_text(encoding="utf8").splitlines()]
            cost = [s["cost_ms"] for s in samples if s["end"]>runner.run["launch"]]
            rows.append(dict(rep=rep,on=enabled,ready_ms=row["ready_ms"],
                             frame_ms=base.distribution(data["frame_ms"])["p95"],
                             step_us=base.distribution(data["us"])["p95"],
                             collector_core_pct=100*runner.run["collector_cpu_s"]/runner.seconds,
                             p95_ms=base.distribution(cost)["p95"] if cost else None,
                             result=verdict["result"]))
            base.write_table(report/"overhead.csv",rows)
    budget = config["budget"]
    stats = {}
    for metric in ("ready_ms","frame_ms","step_us"):
        off,on = [median(r[metric] for r in rows if r["rep"] and r["on"]==active) for active in (False,True)]
        limit = max(budget["relative"]*off,budget[metric])
        stats[metric] = dict(off=off,on=on,limit=limit,passed=on-off<=limit)
    for metric in ("collector_core_pct","p95_ms"):
        value = max(r[metric] for r in rows if r["on"])
        stats[metric] = dict(maximum=value,limit=budget[metric],passed=value<=budget[metric])
    save(report/"budget.json",stats)
    if any(r["result"]!="clean" for r in rows if r["on"]):
        return 4
    return 0 if all(s["passed"] for s in stats.values()) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("report",type=Path)
    parser.add_argument("test",choices=("contracts","sensitivity","contest","diagnostic","overhead"))
    args = parser.parse_args()
    report,pkg = args.report.resolve(),args.package.resolve()
    config = freeze(report)
    try:
        if args.test=="contracts":
            code = 0 if contracts(report,config,pkg) else 1
        else:
            with exclusive(config["mutex_timeout_s"]):
                if args.test=="sensitivity":
                    code = 0 if sensitivity(report,config) else 1
                else:
                    with fixtures(pkg,report,["fixed"]):
                        if args.test=="overhead":
                            code = overhead(report,pkg,config)
                        else:
                            code = contest(report,pkg,config,args.test=="diagnostic")
    except BlockingIOError as error:
        print(error)
        code = 2
    save(report/"result.json",dict(test=args.test,code=code))
    return code


if __name__=="__main__":
    raise SystemExit(main())
