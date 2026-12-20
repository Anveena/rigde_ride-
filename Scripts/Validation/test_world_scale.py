"""P7. Exercise the packaged PB reader on temporary worlds. All paths relative to repository root."""
from pathlib import Path
import argparse
import math
import random
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zlib import crc32

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_world_baseline import ROOT, SEED, require, wire, read_table, write_table, digest, distribution

LEVELS = {1:1000, 2:10000, 3:100000, 4:500000, 5:1000000}
CASES = ("uniform","dense","route")
MODES = ("null","single","split","low1","low2")
GROUPS = {"Solo":1,"Duo":2,"Cluster":16,"Spread":16}
LOW = ("ViewDistance","AntiAliasing","Shadow","GlobalIllumination","Reflection","PostProcess",
       "Texture","Effects","Foliage","Shading","Landscape")


def position(case,i):
    # Every prefix covers the same test corridor. Additional tiles extend the world away from it.
    if case=="dense" and i<10000:
        return 16+(i//20+.5)*.24,(i%20-9.5)*.28
    if case=="route":
        # One 16x16 spatial tile per contiguous 256-record PB block.
        tile,cell=divmod(i,256)
        return 5+(tile%64*16+cell//16+.5)*.8, (tile//64*16+cell%16-7.5)*1.05
    tile,cell=divmod(i,1000)
    band=tile//32
    offset=(-1 if band%2 else 1)*((band+1)//2)*20
    return 5+(tile%32*50+cell//20+.5)*1.4,(offset+cell%20-9.5)*1.6


def fixture(source,n,case,*,legacy=None):
    rng=random.Random(SEED)
    catalog=wire.read_catalog(source,True)
    scene=next(s for s in catalog["scenes"] if s["id"]=="CollisionLab")
    if legacy is None:
        installed=wire.pb.ObjectDirectory.FromString((source/scene["objects"]).read_bytes())
        legacy=not installed.HasField("identity_version")
    for key in wire.STREAMS:
        if key in scene:
            catalog["files"].remove(scene.pop(key))
    # Compile only the two local templates, never a Python copy of a million expanded meshes.
    data=base.world_objects.profiles()
    base.world_objects.compile_rows([dict(id=k,object=k,positionM=[0,0,0],yaw=0)
                                     for k in ("slab","meadow")],data)
    rows=[]
    for i in range(n):
        x,y=position(case,i)
        rows.append(dict(id=f"Item_{i}",object="slab" if i%10==0 else "meadow",
                         positionM=[round(x,4),round(y,4),0],yaw=rng.choice((0,90,180,270))))
    data["placements"]=rows
    files=wire.object_files(scene,data,legacy=legacy)
    catalog["files"].extend(files)
    files[wire.CATALOG]=wire.catalog_bytes(source,catalog,overrides=files)
    directory=wire.pb.ObjectDirectory.FromString(files[scene["objects"]])
    stream=files[scene["instances"]]
    require(directory.total==n and len(directory.blocks)==math.ceil(n/256) and
            len(directory.definitions)==2 and sum(len(d.parts) for d in directory.definitions)==2,"directory")
    offset=0
    for block in directory.blocks:
        require(block.offset==offset and crc32(stream[offset:offset+block.length])==block.crc32,"block")
        offset+=block.length
    require(offset==len(stream),"stream")
    return files


def launch(install,dest,group,mode,*,runner=None):
    dest.mkdir(parents=True)
    views=2 if mode in ("split","low2") else 1
    low=mode.startswith("low")
    cmds="".join(f"sg.{s}Quality 0," for s in LOW) if low else ""
    opts=base.options(dest.parent,views)
    args=[str(install/"RidgeRide.exe"),*opts,"-LogCmds=LogRideBaseline Verbose",
          f"-ExecCmds={cmds}Automation Now;RunTests RidgeRide.Scale.{group};Quit",
          "-TestExit=Automation Test Queue Empty", "-nullrhi" if mode=="null" else "-RenderOffscreen",
          "-windowed","-ResX=1600","-ResY=900","-unattended","-nosound","-NoSplash","-NoP4",
          f"-UserDir={dest}",f"-abslog={dest/'game.log'}"]
    (dest/"command.txt").write_text(subprocess.list2cmdline(args),encoding="utf8")
    if runner is None:
        from perf_windows import Monitor
        runner=Monitor(dest)
    proc=runner(args,cwd=install,timeout=240,creationflags=subprocess.CREATE_NO_WINDOW)
    seconds=runner.seconds
    log=(dest/"game.log").read_text(encoding="utf-8-sig")
    require(proc.returncode==0 and log.count("Result={Success}")==1 and
            not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail|"
                          r"Failed to compile Material|missing usage flag Nanite|Failed to find package",log),str(dest))
    return log,seconds


def measure(dest,n,case,group,mode,iteration,log,seconds):
    saved=dest/"Saved"
    raw=saved/"Reports/Tests/WorldData"
    load,=read_table(raw/"load.csv")
    chunks=read_table(raw/"blocks.csv")
    require([int(c["ordinal"]) for c in chunks]==list(range(math.ceil(n/256))) and
            sum(int(c["count"]) for c in chunks)==n,"loaded blocks")
    seats=GROUPS[group]
    render=mode!="null"
    views=2 if mode in ("split","low2") else 1
    match=re.search(r"ScaleWorld render=(\d+) views=(\d+) seats=(\d+) bodies=(\d+) visuals=(\d+) loaded=(\d+) models=(\d+)",log)
    require(match and tuple(map(int,match.groups()))==(int(render),views,seats,n,n,n,2),str(match))
    require(int(load["hook"])==1 and int(load["visuals"])==n and int(load["actors"])==2,str(load))
    proxies=set(re.findall(r"ScaleMesh (\w+) instances=(\d+) nanite=(\d) cooked=(\d)",log))
    quality=dict(re.findall(r"ScaleQuality sg\.(\w+)=(\d+)",log))
    if render:
        require("Creating D3D12 RHI with Max Feature Level SM6" in log and "PCD3D_SM6" in log and
                (load["width"],load["height"])==("1600","900"),"DX12/viewport")
        require(len(proxies)==2 and sum(int(p[1]) for p in proxies)==n and
                all(p[2]==p[3] for p in proxies),str(proxies))
        require(len(quality)==4 and all((int(v)==0)==mode.startswith("low") for v in quality.values()),str(quality))
    else:
        require("Null" in log and not proxies,"no render")
    steps=read_table(saved/"scale-steps.csv")
    states=read_table(saved/"scale-states.csv")
    require(len(steps)==480 and len(states)==480*seats and
            all(int(s["step"])==i+1 for i,s in enumerate(steps)),"sample window")
    switches=[]
    for i,s in enumerate(states):
        require((int(s["step"]),int(s["seat"]))==(i//seats+1,i%seats+1) and
                all(math.isfinite(float(v)) for v in s.values()),"seat/step")
        if case=="route" and i>=seats:
            def tile(r):
                return math.floor((float(r["x"])-500)/1280)
            if tile(s)>0 and tile(s)!=tile(states[i-seats]):
                switches.append(i//seats+1)
    if case=="route":
        require(switches,"no block boundary crossed")
    warm=steps[120:]
    identity=dict(case=case,instances=n,group=group,seats=seats,mode=mode,iteration=iteration)
    ident=digest((saved/"scale-states.csv").read_bytes())
    queries=digest(str([{k:v for k,v in s.items() if k!="us"} for s in steps]).encode())
    metrics={k:[float(s[k]) for s in warm] for k in warm[0] if k!="step"}
    frames=read_table(saved/"scale-frames.csv")
    if render:
        times=[float(f["draw_ms"]) for f in frames if 120<=int(f["step"])<=480]
        metrics["frame_ms"]=[b-a for a,b in zip(times,times[1:])]
        require(len(times)>=2 and min(metrics["frame_ms"])>0,"viewport draw samples")
    load_frames=read_table(raw/"frames.csv")
    native=raw/("native.txt" if n<=10000 else "scale-native.csv")
    stats=[dict(**identity,metric=k,**distribution(v)) for k,v in metrics.items()]
    vals=distribution(metrics["us"])
    switches=sorted(set(switches))
    boundary=[dict(**identity,step=i,us=steps[i-1]["us"],candidates=steps[i-1]["candidates"]) for i in switches]
    row=dict(**identity,**load,seconds=round(seconds,3),seed=SEED,blocks=len(chunks),models=2,
             max_block_us=max(float(c["us"]) for c in chunks),
             first_draw_ms=load_frames[0]["draw_ms"] if render else "",quality=str(sorted(quality.items())),
             nanite=str(sorted(proxies)),states_sha=ident,queries_sha=queries,native_sha=digest(native.read_bytes()),
             contacts=sum(int(s["body"])>=0 for s in states),switches=len(switches),
             switch_max_us=max((float(b["us"]) for b in boundary),default=0),
             p95_us=vals["p95"],budget_us=100*seats if seats<16 else 2000,maximum_us=vals["maximum"],
             allocations=sum(sum(metrics[k]) for k in ("malloc","realloc")),parses=sum(metrics["parse"]),
             mesh_loads=sum(metrics["mesh"]))
    return row,stats,boundary


def exercise(args):
    package=args.package.resolve()
    report=args.report.resolve()
    report.mkdir(parents=True)
    base.snapshot(report)
    before=base.check_build(package,report,"before")
    runs,tails,crossings,inventory=[],[],[],[]
    for seat in (1,2):
        (report/f"input-{seat}.csv").write_text(base.INPUT,encoding="ascii")
    scratch = ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp:
        install=Path(shutil.copytree(package,Path(tmp)/"Scale",ignore=shutil.ignore_patterns("Profile","Saved")))
        maps=install/"RidgeRide/Maps"
        for level in args.level:
            n=LEVELS[level]
            groups={1:["Solo"],2:["Duo"],3:["Duo"]}.get(level,["Cluster","Spread"])
            for case in args.case:
                print("prepare",level,case,flush=True)
                blobs=fixture(package/"RidgeRide/Maps",n,case,legacy=args.legacy)
                for name,data in blobs.items():
                    (maps/name).write_bytes(data)
                    inventory.append(dict(n=n,case=case,file=name,bytes=len(data),sha256=digest(data),seed=SEED))
                wire.read_catalog(maps,True)
                write_table(report/"fixtures.csv",inventory)
                for mode in args.mode:
                    for group in groups:
                        for rep in range(args.repeats):
                            dest=report/f"L{level}-{case}-{group}-{mode}-{rep}"
                            log,seconds=launch(install,dest,group,mode)
                            row,stats,boundary=measure(dest,n,case,group,mode,rep,log,seconds)
                            runs.append(row)
                            tails.extend(stats)
                            crossings.extend(boundary)
                            write_table(report/"runs.csv",runs)
                            write_table(report/"tails.csv",tails)
                            if crossings:
                                write_table(report/"boundaries.csv",crossings)
                            print(dest.name,seconds,row["p95_us"],row["allocations"],row["contacts"],flush=True)
                            for prior in runs[:-1]:
                                if (prior["instances"],prior["case"],prior["group"])==(n,case,group):
                                    for k in ("native_sha","states_sha","queries_sha"):
                                        require(row[k]==prior[k],f"{dest}: {k} changed")
                            require(not (row["allocations"] or row["parses"] or row["mesh_loads"]),str(dest))
    require(before==base.check_build(package,report,"after"),"package changed")
    print("PASS",len(runs),report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("report",type=Path)
    parser.add_argument("--legacy",action="store_true",default=None,help="emit frozen pre-identity PB for byte-identical comparisons")
    parser.add_argument("--level",type=int,nargs="+",choices=LEVELS,default=list(LEVELS))
    parser.add_argument("--case",nargs="+",choices=CASES,default=CASES)
    parser.add_argument("--mode",nargs="+",choices=MODES,default=MODES)
    parser.add_argument("--repeats",type=int,choices=(1,6),default=1)
    exercise(parser.parse_args())
