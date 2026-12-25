"""P00-G13. PowerShell from Sports, new output directory on every invocation."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import perf_environment as env
import perf_matrix as matrix
import test_world_baseline as base
from perf_rules import save, read
from perf_judge import POLICY, verdict
from perf_checks import checks


def freeze(out,args,*,order=None):
    config=env.freeze(out)
    base.snapshot(out)
    with (out/"power.txt").open("wb") as f:
        subprocess.run(["powercfg","/getactivescheme"],stdout=f,check=True)
    source=out/"Tools"
    source.mkdir()
    for path in [*HERE.glob("perf_*.*"),*HERE.glob("test_world*.py"),HERE/"test_contact_index.py",
                 HERE/"test_index_build.py",HERE/"world_trial.py",HERE/"report_world_scale.py"]:
        shutil.copyfile(path,source/path.name)
    setup=dict(policy=POLICY,mode=args.mode,package=str(args.package),reference=str(args.reference),
               modules=args.modules,rollback=str(args.rollback),probe=str(args.probe),
               utc=time.time(),qpc=time.perf_counter(),cache="fresh UserDir; OS/driver unmanaged",
               python=sys.executable,seed=base.SEED,input=base.INPUT,window=[121,480],
               historical=dict(resolution=[1600,900],render="offscreen"),
               present=dict(resolution=[3840,2160],internal=100,render="D3D12 Present"),
               order=order if order is not None else
                     {k:list(matrix.sequence(k,runtime=args.modules==["runtime"])) for k in matrix.PHASES})
    save(out/"setup.json",setup)
    return config


def collect(args,out):
    config=freeze(out,args)
    with env.exclusive(config["mutex_timeout_s"]):
        if args.mode=="quick":
            with env.fixtures(args.package,out,["fixed","scale"]) as packages:
                for i,case in enumerate(("fixed","scale")):
                    env.one(packages[case],out/f"{i}-{case}",case,config)
        elif args.mode=="compare":
            save(out/"checks.json",checks())
            for tag,pkg in (("N",args.package),("O",args.reference)):
                info=base.check_build(pkg,out,tag)
                base.compare_maps(pkg,base.reference_build(),info)
                if tag=="O":
                    matrix.reference_group(info)
            matrix.collect(out,args.package,args.reference)
            for tag,pkg in (("N",args.package),("O",args.reference)):
                base.require(base.check_build(pkg,out,tag+"-after")==read(out/(tag+"-BuildInfo.json")),"changed package")
        elif args.mode=="stress":
            import perf_stress
            import perf_live
            for module in args.modules:
                try:
                    if module=="scale":
                        perf_stress.collect(out,args.package,args.rollback)
                    elif module=="live":
                        perf_live.collect(out,args.package,args.probe)
                    elif module=="moving":
                        (out/"Moving").mkdir()
                        perf_live.collect(out/"Moving",args.package,args.probe,moving=True)
                    elif module=="legacy":
                        perf_stress.extras(out,args.package,args.reference)
                except Exception:
                    (out/(module+".failure.txt")).write_text(traceback.format_exc(),encoding="utf8")
                    raise
        elif args.mode=="archive":
            from perf_archive import archive
            archive(out/"History",args.dev,args.package,args.reference,args.rollback)


def regenerate(root,out):
    setup=read(root/"setup.json")
    base.require(setup["policy"]==POLICY,"use matching frozen policy")
    out.mkdir(parents=True)
    if (root/"collection-error.json").exists():
        return read(root/"collection-error.json")
    if setup["mode"]=="quick":
        rounds=[]
        issues=set()
        for name in ("0-fixed","1-scale"):
            dest=root/name
            r=read(dest/"verdict.json")
            if r["code"]:
                issues.add("functional")
            else:
                m=read(dest/"metrics.json")
                if name=="1-scale":
                    from perf_stress import verify_row,flags
                    row,_,_=verify_row(dest,(1000,"uniform","Solo","single"))
                    issues.update(flags(row))
                    base.require(row==m,"quick scale replay mismatch")
                else:
                    row,data=base.measure(dest,"real",1,0,29,(dest/"game.log").read_text(encoding="utf-8-sig"),events_dir=out)
                    base.require(m["states_sha"]==row["states_sha"] and
                        base.distribution(data["us"])["p95"]==m["step_us"],"quick fixed replay mismatch")
                    if sum(data["alloc_calls"]):
                        issues.add("functional")
            rounds.append(dict(name=name,result=r,cpu=matrix.cpu(dest)))
        return dict(**verdict(issues),scope="diagnostic only",rounds=rounds)
    if setup["mode"]=="compare":
        return matrix.report_matrix(root,out)
    if setup["mode"]=="archive":
        from perf_archive import verify
        return dict(**verdict(["functional","over_budget","pending"]),historical=verify(root/"History"),
                    scope="reproduced historical failures")
    if setup["mode"]=="stress":
        import perf_stress
        import perf_live
        modules={}
        issues=set()
        for module in setup["modules"]:
            where=out/module
            where.mkdir()
            try:
                if module=="moving":
                    result=perf_live.report(root/"Moving",where,moving=True)
                else:
                    fn={"scale":perf_stress.report,"live":perf_live.report,"legacy":perf_stress.extra_report}[module]
                    result=fn(root,where)
            except Exception:
                result=dict(**verdict(["tool_error"]),error=traceback.format_exc())
            modules[module]=result
            issues.update(set(result["status"])-{"pass"})
        return dict(**verdict(issues),modules=modules)
    raise ValueError(setup["mode"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("quick","compare","stress","archive","rejudge"))
    parser.add_argument("out",type=Path)
    parser.add_argument("--package",type=Path)
    parser.add_argument("--reference",type=Path)
    parser.add_argument("--dev",type=Path)
    parser.add_argument("--rollback",type=Path)
    parser.add_argument("--probe",type=Path)
    modules=("legacy","scale","live","moving")
    parser.add_argument("--modules",choices=modules,nargs="+",default=list(modules))
    parser.add_argument("--from-raw",type=Path)
    args=parser.parse_args()
    out=args.out.resolve()
    if out.exists():
        parser.error("new output directory required")
    try:
        if args.mode=="rejudge":
            result=regenerate(args.from_raw.resolve(),out)
        else:
            for name in ("package","reference","rollback","dev","probe"):
                if getattr(args,name):
                    setattr(args,name,getattr(args,name).resolve())
            if not args.package or len(args.modules)!=len(set(args.modules)):
                raise ValueError("package required, one invocation per module")
            collect(args,out)
            result=regenerate(out,out/"Report")
    except Exception as exc:
        out.mkdir(parents=True,exist_ok=True)
        (out/"failure.txt").write_text(traceback.format_exc(),encoding="utf8")
        result=dict(**verdict(["pending" if isinstance(exc,BlockingIOError) else "tool_error"]),error=repr(exc))
        if args.mode!="rejudge":
            save(out/"collection-error.json",result)
    save(out/"result.json",result)
    print(result["status"],result["code"],out,flush=True)
    return result["code"]


if __name__=="__main__":
    raise SystemExit(main())
