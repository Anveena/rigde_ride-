"""G12. Monitored real Solo and scale L1 Solo probes. All paths relative to the project root."""
import argparse
import ctypes as c
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_world_baseline as base
import test_world_scale as scale
import perf_windows as win
from perf_rules import CONFIG, read, save, replay


@contextmanager
def exclusive(timeout):
    # Kernel object shared across logon sessions. The last handle closing removes it.
    win.kernel.CreateMutexW.restype = c.c_void_p
    handle = c.c_void_p(win.kernel.CreateMutexW(None, False, r"Global\RidgeRide-Performance"))
    if not handle:
        raise BlockingIOError(f"mutex inaccessible: {c.get_last_error()}")
    state = win.kernel.WaitForSingleObject(handle, int(timeout*1000))
    try:
        if state not in (0, 128):
            raise BlockingIOError(f"machine mutex wait: {state}")
        yield
    finally:
        if state in (0, 128):
            win.kernel.ReleaseMutex(handle)
        win.kernel.CloseHandle(handle)


def one(package, dest, case, config):
    runner = win.Monitor(dest, config)
    for seat in (1, 2):
        path = dest.parent/f"input-{seat}.csv"
        if not path.exists():
            path.write_text(base.INPUT, encoding="ascii")
        base.require(path.read_text(encoding="ascii") == base.INPUT, "input changed")
    try:
        if case == "fixed":
            opts = base.options(dest.parent, 1)+["-LogCmds=LogRideBaseline Verbose", "-seconds=5"]
            log = base.run(package, dest, opts, runner=runner)
            row, data = base.measure(dest, "real", 1, 0, 29, log)
            metrics = dict(ready_ms=row["ready_ms"], frame_ms=base.distribution(data["frame_ms"])["p95"],
                           step_us=base.distribution(data["us"])["p95"], states_sha=row["states_sha"])
        else:
            log, seconds = scale.launch(package, dest, "Solo", "single", runner=runner)
            row, stats, _ = scale.measure(dest, 1000, "uniform", "Solo", "single", 0, log, seconds)
            base.require(not (row["allocations"] or row["parses"] or row["mesh_loads"]), str(dest))
            base.write_table(dest/"tails.csv", stats)
            metrics = row
        save(dest/"metrics.json", metrics)
    except Exception as error:
        result = dict(result="functional_failure", code=1, failure=repr(error))
    else:
        result = dict(result="success",code=0)
    if runner.summary:
        result["external_cpu"] = runner.summary["external"]
    save(dest/"verdict.json",result)
    print(dest.name,result,flush=True)
    return result


def freeze(report):
    report.mkdir(parents=True)
    data = CONFIG.read_bytes()
    (report/CONFIG.name).write_bytes(data)
    save(report/"manifest.json", dict(command=sys.argv, python=sys.version, utc=time.time(),
         windows=sys.getwindowsversion().build,
         config_sha256=hashlib.sha256(data).hexdigest(),
         sources={p.name:base.digest(p.read_bytes()) for p in
                  [*sorted(HERE.glob("perf_*.py")),HERE/"test_world_baseline.py",HERE/"test_world_scale.py"]}))
    return json.loads(data)


@contextmanager
def fixtures(pkg, report, cases):
    before = base.check_build(pkg, report, "before")
    scratch = base.ROOT/"Saved/Temp/Tests"
    scratch.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=scratch) as temp:
        packages = {"fixed":pkg}
        if "scale" in cases:
            install = Path(shutil.copytree(pkg, Path(temp)/"Scale", ignore=shutil.ignore_patterns("Profile", "Saved")))
            maps = install/"RidgeRide/Maps"
            files = scale.fixture(pkg/"RidgeRide/Maps", 1000, "uniform")
            for name, data in files.items():
                (maps/name).write_bytes(data)
            base.wire.read_catalog(maps, True)
            save(report/"scale-files.json", {k:base.digest(v) for k,v in files.items()})
            packages["scale"] = install
        yield packages
    base.require(before == base.check_build(pkg, report, "after"), "build changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path)
    parser.add_argument("--package",type=Path)
    parser.add_argument("--cases",nargs="+",choices=("fixed","scale"),default=["fixed","scale"])
    parser.add_argument("--rejudge",type=Path,help="recalculate a round's CPU summary without launching")
    args = parser.parse_args()
    report = args.report.resolve()
    if args.rejudge:
        data = (report/CONFIG.name).read_bytes()
        base.require(base.digest(data)==read(report/"manifest.json")["config_sha256"], "config changed")
        dest = report/args.rejudge
        summary = replay(dest)
        base.require(summary==read(dest/"cpu.json"),"CPU summary mismatch")
        print(json.dumps(summary,ensure_ascii=False,indent=2))
        return read(dest/"verdict.json")["code"]
    if not args.package:
        parser.error("--package required")
    config = freeze(report)
    rounds = []
    try:
        with exclusive(config["mutex_timeout_s"]), fixtures(args.package.resolve(),report,args.cases) as packages:
            for i, case in enumerate(args.cases):
                verdict = one(packages[case],report/f"{i}-{case}",case,config)
                rounds.append(dict(case=case,**verdict))
                if verdict["code"]:
                    break
            result = dict(result=verdict["result"],code=verdict["code"],rounds=rounds)
    except BlockingIOError as error:
        result = dict(result="blocked",code=2,reason=str(error))
    save(report/"result.json",result)
    return result["code"]


if __name__ == "__main__":
    raise SystemExit(main())
