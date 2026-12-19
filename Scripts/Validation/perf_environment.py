"""G12. Monitored real Solo and scale L1 Solo probes. All paths relative to the project root."""
import argparse
import ctypes as c
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_world_baseline as base
import test_world_scale as scale
import perf_windows as win
from perf_rules import Gate, CODES, CONFIG, read, save, judge

now = time.perf_counter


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



@contextmanager
def owned_game(args, cwd, flags):
    # Only the package launcher started here and its descendants belong to this job.
    win.kernel.CreateJobObjectW.restype = c.c_void_p
    job = c.c_void_p(win.kernel.CreateJobObjectW(None,None))
    if not job:
        raise c.WinError(c.get_last_error())
    try:
        with subprocess.Popen(args, cwd=cwd, creationflags=flags) as process:
            if not win.kernel.AssignProcessToJobObject(job,c.c_void_p(int(process._handle))):
                error = c.WinError(c.get_last_error())
                process.wait()
                raise error
            try:
                yield process
            finally:
                # A stalled launcher must not leave a child contaminating the next group.
                if process.poll() is None:
                    if not win.kernel.TerminateJobObject(job,1):
                        raise c.WinError(c.get_last_error())
                    process.wait()
    finally:
        win.kernel.CloseHandle(job)

class Blocked(Exception):
    pass


class Monitor:
    """Callable runner for baseline.run and scale.launch. One fresh preflight per process."""
    def __init__(self, dest, config, diagnostic=False, inject=None, enabled=True):
        self.dest, self.cfg, self.inject = dest, config, inject
        self.enabled = enabled
        self.roots = set()
        self.run = dict(diagnostic=diagnostic, enabled=enabled)
        self.seconds = 0
        self.reader = self.previous = None
        self.deadline = None

    def sample(self):
        period = self.cfg["period_ms"]/1000
        if self.deadline is not None:
            time.sleep(max(0, self.deadline-now()))
        start = now()
        try:
            if self.reader is None:
                self.reader = win.Reader()
            snapshot = self.reader.snapshot()
            if self.previous is None:
                self.deadline = snapshot["t"]+period
                self.previous = snapshot
                self.last = snapshot["t"]
                return None
            row = win.interval(self.previous, snapshot, self.roots)
            self.previous = snapshot
        except (OSError, ValueError, RuntimeError, KeyError, AttributeError) as e:
            row = dict(start=self.last, end=now(), errors=[str(e)])
            self.previous = None
        self.deadline = max(start, self.deadline or start)+period
        row["dt_ms"] = (row["end"]-row["start"])*1000
        self.last = row["end"]
        row["cost_ms"] = (now()-start)*1000
        self.trace.write(json.dumps(row, separators=(",", ":"), allow_nan=False)+"\n")
        self.trace.flush()
        return row

    def preflight(self):
        gate = Gate(self.cfg)
        start = self.last = now()
        while True:
            row = self.sample()
            if row and gate.sample(row) and now()-start < self.cfg["timeout_s"]:
                self.run["preflight"] = "clean"
                return
            elapsed = now()-start
            if self.run["diagnostic"] and elapsed*1000 >= self.cfg["idle_ms"]:
                self.run["preflight"] = "diagnostic_only"
                return
            if elapsed >= self.cfg["timeout_s"]:
                self.run["preflight"] = "timeout"
                self.run["last_active"] = list(gate.active.values())
                raise Blocked()

    def __call__(self, args, *, cwd, timeout, creationflags, check=False):
        with (self.dest/"trace.jsonl").open("x", encoding="utf8") as self.trace:
            try:
                self.preflight()
                self.run["launch"] = now()
                timer = time.process_time()
                with owned_game(args, cwd, creationflags) as process:
                    self.run["root"] = win.process_id(process)
                    self.roots.add(self.run["root"])
                    if self.inject:
                        self.inject(self.run)
                    while process.poll() is None:
                        if now()-self.run["launch"] > timeout:
                            self.run["timeout"] = True
                            raise subprocess.TimeoutExpired(args, timeout)
                        if self.enabled:
                            self.sample()
                        else:
                            time.sleep(self.cfg["period_ms"]/1000)
                    self.run.update(exit=now(), returncode=process.returncode)
                    self.seconds = self.run["exit"]-self.run["launch"]
                    self.run["collector_cpu_s"] = time.process_time()-timer
                    if self.enabled:
                        self.sample()
                    self.run["game_tree"] = sorted(self.roots)
                    if self.enabled and self.previous:
                        self.run["survivors"] = sorted(self.roots.intersection(
                            p[0] for p in self.previous["processes"].values()))
                    result = subprocess.CompletedProcess(args, process.returncode)
                    if check:
                        result.check_returncode()
                    return result
            finally:
                if self.reader:
                    self.reader.close()


def one(package, dest, case, config, diagnostic=False, inject=None, enabled=True):
    if not enabled and not diagnostic:
        raise ValueError("unmonitored run is calibration only")
    runner = Monitor(dest, config, diagnostic, inject, enabled)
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
    except Blocked:
        pass
    except Exception as error:
        runner.run["failure"] = repr(error)
    save(dest/"run.json", runner.run)
    verdict = judge(dest, config)
    save(dest/"verdict.json", verdict)
    print(dest.name, verdict["result"], verdict["environment"], verdict["errors"], verdict["failure"], flush=True)
    return verdict


def freeze(report):
    report.mkdir(parents=True)
    data = CONFIG.read_bytes()
    (report/CONFIG.name).write_bytes(data)
    try:
        hardware = win.adapters()
    except OSError as error:
        hardware = dict(error=str(error))
    save(report/"manifest.json", dict(command=sys.argv, python=sys.version, utc=time.time(),
         adapters=hardware, windows=sys.getwindowsversion().build,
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


def paired(report, config, order, launch, diagnostic=False):
    """G13 callback receives slot, attempt, destination. Only a complete clean group is eligible."""
    history = []
    for attempt in range(1 if diagnostic else 1+config["max_retries"]):
        if attempt:
            time.sleep(config["cooldown_ms"]/1000)
        folder = report/f"attempt-{attempt}"
        folder.mkdir()
        results = []
        for i, slot in enumerate(order):
            v = launch(slot, attempt, folder/f"{i}-{slot}")
            results.append(v["result"])
            if v["result"] in ("functional_failure", "blocked"):
                break
        if "functional_failure" in results:
            status = "functional_failure"
        elif "blocked" in results:
            status = "blocked"
        elif diagnostic:
            status = "diagnostic"
        elif all(r == "clean" for r in results):
            status = "clean"
        else:
            status = "pending"
        history.append(dict(attempt=attempt, order=order, results=results, eligible=status=="clean"))
        save(folder/"group.json", history[-1])
        if status != "pending":
            break
    return dict(result=status, code=CODES[status], history=history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path)
    parser.add_argument("--package",type=Path)
    parser.add_argument("--cases",nargs="+",choices=("fixed","scale"),default=["fixed","scale"])
    parser.add_argument("--diagnostic",action="store_true")
    parser.add_argument("--rejudge",type=Path,help="relative round directory under report")
    args = parser.parse_args()
    report = args.report.resolve()
    if args.rejudge:
        data = (report/CONFIG.name).read_bytes()
        base.require(base.digest(data)==read(report/"manifest.json")["config_sha256"], "config changed")
        result = judge(report/args.rejudge, json.loads(data))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result["code"]
    if not args.package:
        parser.error("--package required")
    config = freeze(report)
    try:
        with exclusive(config["mutex_timeout_s"]), fixtures(args.package.resolve(),report,args.cases) as packages:
            def launch(slot, attempt, dest):
                return one(packages[slot],dest,slot,config,args.diagnostic)
            result = paired(report,config,args.cases,launch,args.diagnostic)
    except BlockingIOError as error:
        result = dict(result="blocked", code=CODES["blocked"], reason=str(error))
    save(report/"result.json", result)
    return result["code"]


if __name__ == "__main__":
    raise SystemExit(main())
