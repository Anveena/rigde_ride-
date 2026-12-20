"""Validate exact P4/P5 traces, clock precision, cursor isolation and allocation counters."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import shutil
import json
import math

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_world_migration import REPORTS, require, read_table


CLOCKS = (256,512,1024,2048,4096,8192,16384,32768,90000,140000,262144,524288)


def check_live_clock(dest, clocks, case, seats, start, end):
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    if "legacy step-only from" in log:
        # The relative runtime has one exact control across QPC precision bins.
        require(log.count("legacy step-only from") == seats, f"legacy inputs {dest}")
        origin = 0
        if not (clocks / case / "Saved" / f"clock-0-{seats}.csv").exists():
            clocks = base.ROOT / "Saved/Reports/Tests/Input/G16/InputG1603/Clock"
    else:
        # Historical builds add their absolute QPC epoch before consuming input.
        require(math.frexp(start)[1] == math.frexp(end)[1], f"QPC boundary during {dest}")
        origin, = (t for t in CLOCKS if math.frexp(t)[1] == math.frexp(start)[1])
    reference = clocks / case / "Saved" / f"clock-{origin}-{seats}.csv"
    expected = read_table(reference)
    actual = read_table(dest / "Saved/Reports/Tests/WorldData/states.csv")[:base.END*seats]
    require(len(expected) == len(actual) == base.END*seats, str(dest))
    for a,b in zip(expected, actual, strict=True):
        require(a == b, f"{dest} clock {origin}: {a} != {b}")
    return origin, base.digest(json.dumps(expected).encode())


def exercise(package,report,control_dir=None):
    report.mkdir(parents=True)
    base.check_build(package,report,"package")
    summary = []
    scratch = base.ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as temp:
        install=Path(temp)/"Probe"
        shutil.copytree(package,install,ignore=shutil.ignore_patterns("Profile","Saved"))
        for case in base.CASES:
            files,_ = base.fixture(case,package/"RidgeRide/Maps",Path(temp))
            for name in base.STREAMS:
                path = install/"RidgeRide/Maps"/name
                if name in files:
                    path.write_bytes(files[name])
                else:
                    path.unlink(missing_ok=True)
            dest = report/case
            tests = ["RidgeRide.Optimization.Clock"]
            if case=="real":
                tests.extend(["RidgeRide.Optimization.Index","RidgeRide.Optimization.Volume"])
            opts = "--scene CollisionLab --mode free --quick_start 1 --p1_rider Rider01 --vehicle bike".split()
            log = base.run(install,dest,opts+["-LogCmds=LogRideBaseline Verbose", "-ExecCmds=Automation RunTests "+"+".join(tests)+";Quit",
                                            "-TestExit=Automation Test Queue Empty"])
            require(log.count("Result={Success}")==len(tests),str(dest))
            for seats in (1,2):
                relative = (dest/"Saved"/f"clock-0-{seats}.csv").exists()
                for clock in ((0, *CLOCKS) if relative else CLOCKS):
                    suffix = f"{clock}-{seats}.csv"
                    contacts = read_table(dest/"Saved"/("contact-"+suffix))
                    if control_dir and (clock or (control_dir/case/"Saved"/("clock-"+suffix)).exists()):
                        for kind in ("clock-", "contact-"):
                            name = kind+suffix
                            before = read_table(control_dir/case/"Saved"/name)
                            after = read_table(dest/"Saved"/name)
                            require(len(before)==len(after)==base.END*seats, f"{case}/{name}")
                            for a,b in zip(before,after,strict=True):
                                require(a==b, f"{case}/{name}: {a} != {b}")
                    require(len(contacts)==base.END*seats, str(dest))
                    for i,row in enumerate(contacts):
                        require(int(row["step"]) == 1+i//seats and int(row["seat"]) == 1+i%seats
                                and row["hook"] == row["resets"] == "1", f"{dest}: {row}")
                        if i >= base.WARMUP*seats:
                            require(row["malloc"] == row["realloc"] == "0", f"{dest}: {row}")
                        if case=="empty":
                            require(row["body"]=="-1" and row["invalidations"]==row["hits"]==row["updates"]=="0",
                                    f"{dest}: {row}")
                        elif i>=seats:
                            require(row["invalidations"]=="1", f"{dest}: {row}")
                    hit_steps = sum(int(r["body"])>=0 and r["step"]==r["hit_step"] for r in contacts)
                    if case=="real":
                        require(hit_steps>0, f"No object contacts at {clock}, {seats} seats")
                    keys = "support candidates triangles resets invalidations hits updates malloc realloc free".split()
                    for window,start in (("all",0),("warm",base.WARMUP*seats)):
                        summary.append(dict(case=case,seats=seats,clock=clock,window=window,
                            contact_steps=sum(int(r["body"])>=0 and r["step"]==r["hit_step"] for r in contacts[start:]),
                            **{k:sum(int(r[k]) for r in contacts[start:]) for k in keys}))
            base.write_table(report/"summary.csv",summary)
            for seats in ((1,2) if case=="real" else (1,)):
                for clock,control in ((90000,"P4Baseline407"),(140000,"P5Control407")):
                    original=REPORTS/"P0"/control/f"{case}-{seats}-0"/"Saved/Reports/Tests/WorldData/states.csv"
                    before=read_table(original)[:480*seats]
                    after=read_table(dest/"Saved"/f"clock-{clock}-{seats}.csv")
                    require(len(before)==len(after)==480*seats,str(dest))
                    for a,b in zip(before,after,strict=True):
                        require(a==b,f"{case}-{seats} {clock}: {a} != {b}")
                    print("PASS",case,seats,clock,len(after),flush=True)


if __name__=="__main__":
    exercise(*(Path(x).resolve() for x in sys.argv[1:]))
