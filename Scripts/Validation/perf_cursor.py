"""P00-G28. Recover G11's strict failures, then attribute them on an isolated scale probe."""
from collections import Counter
import argparse
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path("Scripts/Validation").resolve()))
import perf_probe
import test_world_scale as scale
from perf_archive import G10, G11, sha
from perf_environment import exclusive, freeze
from perf_matrix import cpu
from perf_rules import read, save
from perf_stress import matrix, verify_row
from test_world_baseline import ROOT, check_build, digest, read_table, write_table, require

ARCHIVE = ROOT/"Saved/Reports/Tests/Performance/G13/History01/History"
EXE = "RidgeRide/Binaries/Win64/RidgeRide.exe"
CLUSTERS = {run:spec for run,spec in matrix() if spec[2:] == ("Cluster","null")}


def steps(path):
    data = read_table(path/"scale-steps.csv")
    require(len(data) == 480 and all(int(s["step"]) == i and int(s["hits"])+int(s["misses"]) ==
            int(s["support"]) for i,s in enumerate(data,1)), str(path))
    return [{k:v for k,v in s.items() if k != "us"} for s in data]


def history(out, raw=G11):
    """Return the original strict failure bit only after verifying the precise historical differences."""
    out.mkdir(parents=True)
    manifest = {r["file"]:r["sha256"] for r in read_table(ARCHIVE/"manifest.csv")}

    def frozen(name):
        path = ARCHIVE/"G11"/name
        require(sha(path) == manifest["G11/"+name], name)
        return path

    runs = {}
    batches = {"Base":raw/"Base", "Candidate":raw/"Historical" if (raw/"Historical").is_dir() else raw/"Candidate"}
    for tag,version in (("Base","WorldP704"),("Candidate","StepG1002")):
        batch = batches[tag]
        info = read(frozen(tag+"/before-BuildInfo.json"))
        require(info["Version"] == version and info == read(batch/"before-BuildInfo.json") ==
                read(batch/"after-BuildInfo.json"), tag)
        require(read_table(batch/"fixtures.csv") == read_table(frozen("Base/fixtures.csv")), tag)
        for seat in (1,2):
            require((batch/f"input-{seat}.csv").read_text("ascii") == scale.base.INPUT, tag)
        runs[tag] = read_table(frozen(tag+"/runs.csv"))
    control = G11/"Control"
    require(read(control/"before-BuildInfo.json")["Version"] == "StepG1001", "wrong G10 control")
    checks, changes = [], []
    for (run,(n,case,group,mode)), a,b in zip(matrix(),runs["Base"],runs["Candidate"],strict=True):
        seats = scale.GROUPS[group]
        traces = []
        for tag,row in (("Base",a),("Candidate",b)):
            require((int(row["instances"]),row["case"],row["group"],row["mode"],int(row["seats"])) ==
                    (n,case,group,mode,seats), run)
            dest = batches[tag]/run/"Saved"
            native = dest/"Reports/Tests/WorldData"/("native.txt" if n <= 10000 else "scale-native.csv")
            state = dest/"scale-states.csv"
            expected = frozen(f"{tag}/{run}/Saved/scale-steps.csv")
            trace = steps(dest)
            require(trace == steps(expected.parent) and digest(str(trace).encode()) == row["queries_sha"] and
                    sha(native) == row["native_sha"] and sha(state) == row["states_sha"], f"{tag}/{run}")
            traces.append(trace)
        require(a["native_sha"] == b["native_sha"] and a["states_sha"] == b["states_sha"], run)
        states = read_table(raw/"Base"/run/"Saved/scale-states.csv")
        require(len(states) == seats*480 and all(int(s["step"]) == i//seats+1 and int(s["seat"]) == i%seats+1
                for i,s in enumerate(states)), run)
        contacts = sum(int(s["body"]) >= 0 for s in states)
        require(contacts == int(a["contacts"]) == int(b["contacts"]), run)
        extra = mode == "null" and seats == 16
        if extra:
            prior = control/run/"Saved"
            require(steps(prior) == traces[0] and sha(prior/"scale-states.csv") == a["states_sha"], run)
        start = len(changes)
        for x,y in zip(*traces,strict=True):
            if x != y:
                keys = [k for k in x if x[k] != y[k]]
                require(keys == ["hits","misses"] and group == "Cluster" and int(x["step"]) <= 120, run)
                changes.append(dict(run=run,step=x["step"],fields="hits misses",support=x["support"],
                                    before=x["hits"]+" "+x["misses"],after=y["hits"]+" "+y["misses"]))
        checks.append(dict(run=run,seat_steps=len(states),body_contacts=contacts,native_sha=a["native_sha"],
                           states_contacts_sha=a["states_sha"],queries_0026=a["queries_sha"],
                           queries_0027=b["queries_sha"],control_matches_0026=1 if extra else "",
                           strict=int(start == len(changes)),changed_steps=len(changes)-start))
    write_table(out/"states-contacts.csv",checks)
    write_table(out/"strict.csv",changes)
    require(changes == read_table(frozen("scale-changes.csv")) and len(changes) == 200 and
            sum(1-c["strict"] for c in checks) == 30 and sum(c["seat_steps"] for c in checks) == 496800,
            "strict failure changed")
    summary = dict(raw=str(raw),groups=len(checks),strict_groups_failed=30,steps_changed=len(changes),
                   seat_steps_identical=sum(c["seat_steps"] for c in checks),
                   body_contacts=sum(c["body_contacts"] for c in checks),
                   control_matches=sum(c["control_matches_0026"] == 1 for c in checks),
                   lost_hits=sum(int(c["before"].split()[0])-int(c["after"].split()[0]) for c in changes),
                   last_step=max(int(c["step"]) for c in changes),code=1)
    save(out/"result.json",summary)
    print(summary)
    return summary["code"]


def build(package, temp):
    info = perf_probe.prepare(package,temp)
    header = Path(__file__).resolve().with_suffix(".inl")
    previous = G10.parent/"Before/BikeSimulation.cpp"
    old = previous.read_text(encoding="utf8")
    require(old.count("RideSurface::ResetSupportCursor();") == 1 and "RideSurface::ResetSupportCursor();" in
            old.split("void FBikeSimulation::AdvanceTo(")[1].split("\n}")[0], "check pre-G10 reset policy")
    sources = {}
    # Insert observers in temporary translation units only. All resets and support results remain intact.
    for name, patches in {
        "Tests/World/WorldScaleTests.cpp":[
            ("                RideBaseline::Current=&Q;", "                RideCursor::Step=Index;\n", ""),
            ("                RideBaseline::Current=nullptr;", "", "\n                RideCursor::Step=0;"),
            ("            Save(TEXT(\"scale-steps.csv\"),Steps);", "            RideCursor::Dump();\n", "")],
        "Simulation/Bike/BikeSimulation.cpp":[
            ("        RideSurface::ResetSupportCursor();\n        const double StepEnd", "        RideCursor::Advance();\n", ""),
            ("void FBikeSimulation::MoveAfterContact(const FVector& Correction)\n{", "",
             "\n    RideCursor::FCorrection CursorScope(Identity.Seat,State.bGrounded,Correction);")],
        "World/Terrain/RideSurface.cpp":[
            ("        Cursor={};", "        RideCursor::Invalidate(Cursor.Generation,Cursor.Key);\n", ""),
            ("        const int32 Index=Scene.Support(FVector(P.X,P.Y,Ceiling),Result.Height,Result.Gradient,&Cursor);",
             "        const RideCursor::FKey Before{Cursor.Generation,Cursor.Key};\n",
             "\n        RideCursor::Observe(Before,{Cursor.Generation,Cursor.Key},P);")]
    }.items():
        cpp = ROOT/"Source/RidgeRide"/name
        source = cpp.read_text(encoding="utf8")
        source = source.replace(f'#include "{cpp.stem}.h"', f'#include "{cpp.with_suffix(".h").as_posix()}"')
        for match,before,after in patches:
            require(source.count(match) == 1, f"probe site changed: {match}")
            source = source.replace(match,before+match+after)
        sources[cpp] = f'#include "{header.as_posix()}"\n#line 1 "{cpp.as_posix()}"\n'+source
    perf_probe.relink(package,temp,info,sources,[header,Path(__file__),previous])


def run(package, temp, out):
    config = freeze(out)
    probe = temp/"Probe"
    with exclusive(config["mutex_timeout_s"]), TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as scratch:
        scale.base.snapshot(out)
        info = check_build(package,out,"source")
        meta = read(temp/"probe.json")
        require(meta["version"] == info["Version"] and meta["changed"] == [EXE] and
                meta["original"] == info["Files"][EXE], "probe source")
        for name, expected in info["Files"].items():
            require(sha(probe/name).upper() == (meta["probe"].upper() if name == EXE else expected), name)
        save(out/"probe.json",meta)
        for seat in (1,2):
            (out/f"input-{seat}.csv").write_text(scale.base.INPUT,encoding="ascii")
        install = Path(shutil.copytree(probe, Path(scratch)/"Scale"))
        maps = install/"RidgeRide/Maps"
        fixtures = read_table(ARCHIVE/"G11/Base/fixtures.csv")
        inventory = []
        for name,(n,case,group,mode) in CLUSTERS.items():
            blobs = scale.fixture(package/"RidgeRide/Maps",n,case,legacy=True)
            historical = {r["file"]:r["sha256"] for r in fixtures if int(r["n"]) == n and r["case"] == case}
            require(set(blobs) == set(historical),name)
            for file,blob in blobs.items():
                h = digest(blob)
                inventory.append(dict(run=name,file=file,sha256=h,original=historical[file],same=int(h == historical[file])))
                require(h == historical[file],file)
                (maps/file).write_bytes(blob)
            write_table(out/"fixtures.csv",inventory)
            scale.wire.read_catalog(maps,True)
            print(name,flush=True)
            scale.launch(install,out/name,group,mode)
        require(info == check_build(package,out,"after"),"source changed")


def validate_calls(calls,totals):
    prior = (0,0)
    counts = Counter()
    for c in calls:
        i,j = int(c["step"]),int(c["call"])
        require(prior < (i,j) and 1 <= i <= len(totals) and 1 <= j <= int(totals[i-1]["support"]) and
                1 <= int(c["correction"]) <= int(totals[i-1]["corrections"]) and 1 <= int(c["seat"]) <= 16,
                "unexpected support call")
        require(c["gen"] == c["old_gen"] == c["reset_gen"] != "0" and
                c["key_x"] == c["old_x"] == c["reset_x"] and c["key_y"] == c["old_y"] == c["reset_y"],
                "correction did not invalidate the reusable key")
        prior = i,j
        counts[i] += 1
    return counts


def audit(raw,out):
    out.mkdir(parents=True)
    original = read(raw/"source-BuildInfo.json")
    meta = read(raw/"probe.json")
    require(original == read(raw/"after-BuildInfo.json") and original["Files"][EXE] == meta["original"]
            and meta["version"] == original["Version"] and meta["changed"] == [EXE], "probe changed")
    inventory = read_table(raw/"fixtures.csv")
    for seat in (1,2):
        require((raw/f"input-{seat}.csv").read_text("ascii") == scale.base.INPUT,"input changed")
    changes = read_table(ARCHIVE/"G11/scale-changes.csv")
    proof, first, differences, usage = [], [], [], []
    for name,spec in CLUSTERS.items():
        dest = raw/name
        saved = dest/"Saved"
        expected = {r["file"]:r["sha256"] for r in read_table(ARCHIVE/"G11/Base/fixtures.csv")
                    if int(r["n"]) == spec[0] and r["case"] == spec[1]}
        records = [r for r in inventory if r["run"] == name]
        require(len(records) == len(expected) and {r["file"]:r["original"] for r in records} == expected and
                all(r["sha256"] == r["original"] for r in records),name)
        verify_row(dest,spec)
        usage.append(dict(run=name,**cpu(dest)))
        calls = read_table(saved/"cursor-calls.csv")
        totals = read_table(saved/"cursor-totals.csv")
        counts = validate_calls(calls,totals)
        stack = (saved/"cursor-stack.txt").read_text(encoding="utf-8-sig")
        reset,support = stack.split("[support]")
        require("MoveAfterContact" in reset and "MoveAfterContact" in support and
                "Support" in support and "Separate" in support and "Resolve" in support, "first stack: "+name)
        first.append(dict(run=name,**calls[0],stack=str(saved/"cursor-stack.txt")))
        historical = ARCHIVE/"G11"
        old,new = (steps(historical/tag/name/"Saved") for tag in ("Base","Candidate"))
        actual = steps(saved)
        for x,y,z,t in zip(old,new,actual,totals,strict=True):
            i = int(x["step"])
            require(z["step"] == t["step"] and t["advances"] == "16" and z["support"] == t["support"] and
                    z["hits"] == t["hits"] and int(t["old_hits"])-int(z["hits"]) == counts[i], name+str(i))
            for k in y:
                if y[k] != z[k]:
                    differences.append(dict(run=name,step=i,field=k,before=y[k],after=z[k]))
            require(x["support"] == y["support"] == z["support"] and x["hits"] == t["old_hits"] and
                    y["hits"] == t["hits"] and int(x["misses"])+counts[i] == int(y["misses"]),name+str(i))
        ref = G11/"Candidate"/name/"Saved"
        require(sha(saved/"scale-states.csv") == sha(ref/"scale-states.csv"), "probe state or contact: "+name)
        for row in changes:
            if row["run"].split("-")[:3] != name.split("-")[:3]:
                continue
            i = int(row["step"])
            require(int(row["before"].split()[0])-int(row["after"].split()[0]) == counts[i] > 0,name)
            proof.append(dict(**row,probe=name,lost_hits=counts[i],
                              calls=" ".join(c["call"] for c in calls if int(c["step"]) == i)))
    write_table(out/"first.csv",first)
    write_table(out/"attribution.csv",proof)
    write_table(out/"cpu.csv",usage)
    if differences:
        write_table(out/"other-counters.csv",differences)
    require(len(proof) == len(changes) == 200 and len({p["run"] for p in proof}) == 30 and
            sum(p["lost_hits"] for p in proof) == 1180, "unattributed historical changes")
    controls = []
    for key in ("reset_gen","old_y","seat","call"):
        try:
            validate_calls([dict(calls[0],**{key:"-9999"})],totals)
        except ValueError:
            controls.append(key)
        else:
            raise AssertionError(key)
    result = dict(probe=meta["version"],diagnostic_groups=len(first),reconstructed_steps=480*len(first),
                  mapped_steps=len(proof),historical_strict_code=1,other_counter_changes=len(differences),
                  rejected=controls,code=0)
    save(out/"result.json",result)
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command",required=True)
    for key,names in (("history","out"),("build","package temp"),("run","package temp out"),("audit","raw out")):
        p = modes.add_parser(key)
        for arg in names.split():
            p.add_argument(arg,type=Path)
        if key == "history":
            p.add_argument("--raw",type=Path,default=G11,help="new Base and Candidate from 0026 and 0027")
    options = vars(parser.parse_args())
    action = options.pop("command")
    raise SystemExit({"history":history,"build":build,"run":run,"audit":audit}[action](
        **{k:p.resolve() for k,p in options.items()}))
