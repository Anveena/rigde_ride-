"""G28. Frozen G11 matrix and an independent migrated runtime comparison."""
import argparse
from collections import Counter
from pathlib import Path
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_archive
import perf_matrix as matrix
import perf_suite
import test_world_baseline as base
from perf_attribution import G13, G11, KEY, index, diagnose, rebuild
from perf_judge import POLICY, verdict
from perf_rules import read, save
from report_capacity_scale import projection
from test_world_baseline import digest, read_table, write_table, require

ARCHIVE = G13/"History01/History"


def fixtures(root, package, frozen):
    save(root/"history.json", perf_archive.verify(ARCHIVE))
    proof = []
    for case in base.CASES:
        for tag, source in (("legacy", frozen), ("current", package)):
            folder = root/"Inputs"/tag/case
            folder.mkdir(parents=True)
            files, meta = base.fixture(case, source/"RidgeRide/Maps", folder)
            require(meta["placement_sha"] == perf_archive.sha(ARCHIVE/"Inputs"/case/"Objects.json"), case)
            for name, blob in files.items():
                (folder/name).write_bytes(blob)
            prior = projection(files) if case != "empty" and tag == "current" else files
            expected = {f:(ARCHIVE/"Inputs"/case/f).read_bytes() for f in base.STREAMS
                        if (ARCHIVE/"Inputs"/case/f).is_file()}
            require(prior == expected, f"{case} projected payload changed")
            for name, data in files.items():
                proof.append(dict(case=case, encoding=tag, file=name, placement=meta["placement_sha"],
                                  bytes=len(data), sha256=digest(data), original=digest(expected[name]),
                                  projected=digest(prior[name])))
    write_table(root/"projection.csv", proof)


def collect(args):
    root = args.out
    runtime = args.mode == "runtime"
    options = argparse.Namespace(mode="compare", package=args.package, reference=args.reference,
                                 modules=[args.mode], rollback=args.frozen, probe=None)
    settings = perf_suite.freeze(root, options)
    with perf_suite.env.exclusive(settings["mutex_timeout_s"]):
        save(root/"checks.json", perf_suite.checks())
        packages = {"N":args.package, "O":args.reference, "27":args.frozen}
        for tag, pkg in packages.items():
            info = base.check_build(pkg, root, tag)
            base.compare_maps(pkg, base.reference_build(), info)
            if tag != "N":
                require(info == read(ARCHIVE/("0025-BuildInfo.json" if tag == "O" else "0027-BuildInfo.json")), tag)
        fixtures(root, args.package, args.frozen)
        if args.mode == "prepare":
            return
        matrix.collect(root, args.package, args.reference, frozen=args.frozen, runtime=runtime)
        for tag, pkg in packages.items():
            require(base.check_build(pkg, root, tag+"-after") == read(root/(tag+"-BuildInfo.json")), tag)


def validate(root, runtime):
    order = read(root/"setup.json")["order"]
    require(read(root/"setup.json")["policy"] == POLICY, "policy changed")
    require(read(root/"27-BuildInfo.json") == read(root/"27-after-BuildInfo.json") ==
            read(ARCHIVE/"0027-BuildInfo.json"), "0027 changed")
    require(read(root/"O-BuildInfo.json") == read(ARCHIVE/"0025-BuildInfo.json"), "0025 changed")
    blobs = {}
    for tag in ("legacy", "current"):
        for case in base.CASES:
            folder = root/"Inputs"/tag/case
            data = {k:(folder/k).read_bytes() for k in base.STREAMS if (folder/k).is_file()}
            projected = projection(data) if tag == "current" and case != "empty" else data
            require(projected == {k:(ARCHIVE/"Inputs"/case/k).read_bytes() for k in base.STREAMS
                                  if (ARCHIVE/"Inputs"/case/k).is_file()}, f"{tag}/{case}")
            blobs[tag,case] = {k:digest(v) for k,v in data.items()}
    for phase in matrix.PHASES:
        require(order[phase] == list(matrix.sequence(phase, runtime=runtime)), phase)
        for name in order[phase]:
            case, seat, rep, label = name.split("-")
            tag = "current" if runtime and (phase.startswith("AA") or label[0]=="N") else "legacy"
            header = read(root/phase/(name+".json"))
            require(header["fixture"] == blobs[tag, case if label[1]=="R" else "empty"], name)
            for n in range(1,int(seat)+1):
                require((root/phase/f"input-{n}.csv").read_bytes() ==
                        (G11/"Pairs"/f"input-{n}.csv").read_bytes(), "input")


def summarize(root, report):
    setup = read(root/"setup.json")
    require(setup["modules"] in (["legacy"],["runtime"]), "expected a G28 comparison")
    runtime = setup["modules"] == ["runtime"]
    validate(root, runtime)
    result = matrix.report_matrix(root, report, runtime=runtime)
    decisions = index(read(report/"comparisons.json"))
    original = index(read_table(G11/"all.csv"))
    historical = index(read(G13/"Final-Compare01/comparisons.json"))
    followup = index(read_table(G13/"Final-Compare01/followup.csv"))
    require(len(followup)==49 and len(original)==700 and set(original)==set(historical), "G13 inputs")
    expected = {k for k in original if not runtime or k[1]=="OR-NR"}
    require(set(decisions) == expected, "comparison coverage")
    groups = {"runtime":[], "matrix":[], "cross":[]}
    tables = {}
    for phase in matrix.PHASES:
        runs = report/phase/"runs.csv"
        tables[phase] = {f"{r['case']}-{r['seats']}-{r['iteration']}-{r['variant']}":r
                         for r in read_table(runs)} if runs.exists() else {}
    for k,item in decisions.items():
        r = original[k]
        old = historical[k]
        row = dict(zip(KEY,k), evidence_id="/".join(k), G11=[r["pairs_over"],r["confirm_over"]],
                   G13=old["observed_over"], followup=k in followup,
                   new=k not in followup and "over_budget" in item["status"],
                   reference=read(root/("O-BuildInfo.json" if k[1][0]=="O" else "N-BuildInfo.json"))["Version"],
                   candidate=read(root/"N-BuildInfo.json")["Version"], encoding=setup["modules"][0],
                   status=" ".join(item["status"]), code=item["code"],
                   regression=item.get("regression"), noise=item.get("noise"), resolution=item.get("resolution"),
                   aa_stable=item.get("aa_stable"), reason="缺少样本", source="", check="")
        for phase in matrix.PHASES[2:]:
            for col in ("before","after","delta","tolerance","over","noisy"):
                row[phase+"_"+col] = ""
        if "aa" in item:
            require(rebuild(tables,k)==item, str(k))
            reason = diagnose(item)
            for field in ("reason","source","check"):
                row[field] = reason[field]
            for phase, sample in zip(matrix.PHASES[2:],item["ab"],strict=True):
                for col in ("before","after","over","noisy"):
                    row[phase+"_"+col] = sample["legacy"][col]
                for col in ("delta","tolerance"):
                    row[phase+"_"+col] = sample[col]
        groups[r["source"]].append(row)
    for name, rows in groups.items():
        if rows:
            write_table(report/(name+".csv"),rows)
    tracked = [r for rows in groups.values() for r in rows if r["followup"] or r["new"]]
    write_table(report/"tracked.csv",tracked)
    result.update(tracked=len(tracked), new=sum(r["new"] for r in tracked),
                  regressions=[r["evidence_id"] for rows in groups.values() for r in rows if r["regression"]],
                  by_source={s:dict(Counter(r["status"] for r in rows)) for s,rows in groups.items()})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode",required=True)
    for mode in ("prepare","legacy","runtime","audit"):
        p = modes.add_parser(mode)
        p.add_argument("out",type=Path)
        for field in (["raw"] if mode=="audit" else ["package","reference","frozen"]):
            p.add_argument("--"+field,type=Path,required=True)
    args = parser.parse_args()
    for field,v in vars(args).items():
        if isinstance(v,Path):
            setattr(args,field,v.resolve())
    if args.out.exists():
        parser.error("new output required")
    try:
        if args.mode=="audit":
            result = summarize(args.raw,args.out)
        else:
            collect(args)
            result = verdict([]) if args.mode=="prepare" else summarize(args.out,args.out/"Report")
    except Exception as e:
        args.out.mkdir(exist_ok=True,parents=True)
        (args.out/"failure.txt").write_text(traceback.format_exc(),encoding="utf8")
        result = dict(**verdict(["tool_error"]),error=repr(e))
    save(args.out/"result.json",result)
    print(result["status"],result["code"],args.out,flush=True)
    sys.exit(result["code"])
