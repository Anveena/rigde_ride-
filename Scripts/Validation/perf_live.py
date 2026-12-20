"""Normal D3D12 swapchain and input controls. Never use an offscreen draw as a present."""
import subprocess
import time
import re
import shutil
import math
from collections import defaultdict

import test_world_baseline as base
import test_world_scale as scale
from perf_rules import save, read
from perf_windows import Monitor
from perf_judge import POLICY, verdict, frame_report, route, stats
from perf_matrix import cpu
from perf_archive import sha

DATA="Saved/Reports/Tests/Performance"
# The historical prefix is complete by step 400. All six extra events are
# strictly beyond the 20 s interrupt, including a reset to leave the obstacle.
RECOVERY=base.INPUT+"2520,29,1\n2521,29,0\n2522,6,1\n2640,14,1\n2700,14,0\n2880,6,0\n"
CONTROL=base.INPUT+"".join(f"{1500+i*240},6,{1-i%2}\n" for i in range(40))
# Keep the old replay byte-for-byte. A separate fixture uses the game's normal
# reset action to traverse the finite lab repeatedly during the long window.
MOVING=base.INPUT+"".join(f"{k},29,1\n{k+1},29,0\n{k+2},6,1\n{k+260},14,1\n{k+300},14,0\n{k+400},6,0\n"
                         for k in range(720,12000,720))


def quality(pressure):
    settings={"sg."+s+"Quality":4 if pressure and s=="Shadow" else 3 for s in scale.LOW}
    settings.update({"sg.ResolutionQuality":100,"r.ScreenPercentage":100,
        "r.SecondaryScreenPercentage.GameViewport":100,"r.DynamicRes.OperationMode":0,
        "r.TemporalAA.Upsampling":0,"r.AntiAliasingMethod":2,"r.VSync":0,"t.MaxFPS":0})
    return settings


def launch(pkg,dest,seats,pressure,seconds,*,control=False,interrupt=False,cold=False,overhead=False,moving=False,fixture_options=None,
           snapshot=False,resume=None):
    dest.mkdir(parents=True)
    if fixture_options:
        opts=fixture_options(dest,seats)
    else:
        for seat in range(1,seats+1):
            (dest/f"input-{seat}.csv").write_text(RECOVERY if snapshot else MOVING if moving else CONTROL if control else base.INPUT,encoding="ascii")
        opts=base.options(dest,seats)
    if interrupt:
        opts.append("-forcelogflush")
    settings=quality(pressure)
    commands="r.FullScreenMode 0,r.SetRes 3840x2160f,"+",".join(f"{k} {v}" for k,v in settings.items())
    args=[str(pkg/"RidgeRide.exe"),*opts,"--resolution","3840x2160","--window_mode","fullscreen",
          "-ResX=3840","-ResY=2160","-fullscreen","-ForceRes","-highdpi","-unattended","-NoSplash","-NoP4",
          "-ExecCmds="+commands,f"-seconds={seconds}",f"-UserDir={dest}",f"-abslog={dest/'game.log'}"]
    if interrupt or snapshot:
        # Old G13 probes continue to write positions only. A G17 capture also
        # publishes the complete two-seat simulation in the isolated UserDir.
        scratch=dest/"Saved/Temp"
        scratch.mkdir(parents=True,exist_ok=True)
        (scratch/"SnapshotProbe.enable").touch(exist_ok=False)
        args.append("-LogCmds=LogRideSnapshotProbe Verbose")
        if resume:
            base.require(snapshot and not interrupt,"restore in a fresh control only")
            shutil.copyfile(resume,scratch/"resume.pb")
    if cold:
        args.extend(["-ini:Engine:[SystemSettings]:D3D12.PSO.DriverOptimizedDiskCache=1","-LogCmds=LogD3D12RHI Log"])
    if overhead:
        args.append("-LogCmds=LogRideBaseline Verbose")
    save(dest/"launch.json",dict(settings=settings,utc=time.time(),seats=seats,pressure=pressure,control=control,
        seconds=seconds,interrupt=interrupt,cold=cold,overhead=overhead,moving=moving,snapshot=snapshot))
    (dest/"command.txt").write_text(subprocess.list2cmdline(args),encoding="utf8")
    runner=Monitor(dest)
    try:
        runner(args,cwd=pkg,timeout=20 if interrupt else seconds+90,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    except subprocess.TimeoutExpired:
        if not interrupt:
            raise
        return
    base.require(not interrupt,"diagnostic did not interrupt")


def schedule(moving=False):
    if moving:
        for i in range(12):
            for pressure,seats in [(False,1),(False,2),(True,1),(True,2)][::1 if i%2==0 else -1]:
                yield f"moving-{int(pressure)}-{seats}-{i}",dict(seats=seats,pressure=pressure,seconds=104,moving=True)
        return
    # Short same-input observer controls, separated from the long route.
    for i in range(6):
        for build in (("original","sample") if i%2==0 else ("sample","original")):
            yield f"cost-{i}-{build}",dict(seats=2,pressure=False,seconds=7,overhead=True)
    yield "interrupted",dict(seats=2,pressure=False,seconds=120,interrupt=True)
    for seats in (1,2):
        yield f"latency-{seats}",dict(seats=seats,pressure=False,seconds=104,control=True)
    for pressure in (False,True):
        for seats in (1,2):
            yield f"cold-{int(pressure)}-{seats}",dict(seats=seats,pressure=pressure,seconds=104,cold=True)
    for i in range(12):
        for pressure,seats in [(False,1),(False,2),(True,1),(True,2)][::1 if i%2==0 else -1]:
            yield f"real-{int(pressure)}-{seats}-{i}",dict(seats=seats,pressure=pressure,seconds=104)


def collect(root,pkg,probe,moving=False,*,runs=None,fixture_options=None):
    details=read(probe.parent/"probe.json")
    exe="RidgeRide/Binaries/Win64/RidgeRide.exe"
    original=base.check_build(pkg,root,"original")
    base.require(original["Files"][exe]==details["original"] and sha(probe/exe)==details["probe"],"sample provenance")
    for name,digest in original["Files"].items():
        if name!=exe:
            base.require(sha(probe/name).upper()==digest,name)
    for name in ("probe.json","RideTrace.cpp","cl.rsp","link.rsp","cl.log","link.log"):
        shutil.copyfile(probe.parent/name,root/name)
    plan=dict(schedule(moving)) if runs is None else runs
    save(root/"schedule.json",plan)
    for index,(name,settings) in enumerate(plan.items()):
        if settings.get("overhead"):
            now=time.perf_counter()
            boundary=2**math.frexp(now)[1]
            if boundary-now<60:
                time.sleep(boundary-now+1)
        print("present",index,name,time.time(),flush=True)
        dest=root/name
        try:
            launch(pkg if name.endswith("original") else probe,dest,fixture_options=fixture_options,**settings)
        except Exception as exc:
            save(root/(name+".error.json"),dict(error=repr(exc)))
            if not (dest/"run.json").exists() or read(dest/"run.json").get("survivors"):
                raise


def partition_queue(log, safe):
    """Only associate work that was already reported by the last durable step."""
    rows = []
    for line in log.splitlines():
        match = re.search(r"StreamQueue (\w+) world=(\d+) safe=(\d+) ticket=(\d+)(.*)", line)
        if not match or int(match[3]) > safe:
            continue
        rows.append(dict(event=match[1], world=match[2], safe=int(match[3]), ticket=int(match[4]),
                         fields=dict(re.findall(r"(\w+)=([^ ]+)", match[5]))))
    return rows[-32:]


def recover(dest):
    """Keep only steps durably recorded for every seat. Never manufacture an interrupted tail."""
    data=dest/DATA
    launch_info=read(dest/"launch.json")
    count=launch_info["seats"]
    snapshots=dest/"Saved/Reports/Tests/Snapshot"
    if launch_info.get("snapshot") or snapshots.is_dir():
        data=snapshots
    safe=defaultdict(dict)
    for item in base.read_table(data/"safe.csv"):
        if None not in item.values():
            safe[int(item["step"])][int(item["seat"])]=item
    common={k for k,v in safe.items() if set(v)==set(range(1,count+1))}
    checkpoint={}
    if data==snapshots:
        # Exclude *.pb.tmp and any in-flight safe.csv row. Checkpoints have
        # unique names and are renamed only after both positions are flushed.
        files={int(p.stem.split("-")[1]):p for p in data.glob("safe-*.pb")}
        base.require(files and set(files)<=common,"incomplete snapshot or missing seats")
        index=max(files)
        base.require(sorted(files)==list(range(60,index+1,60)),"checkpoint gap")
        path=files[index]
        checkpoint=dict(path=path.relative_to(dest).as_posix(),sha256=sha(path),
                        bytes=path.stat().st_size,checkpoints=len(files))
    else:
        index=max(common)
    events=base.read_table(data/"input.csv")
    recorded={p.name:base.read_table(p) for p in dest.glob("input-*.csv")}
    base.require(len(recorded)==count and index>=420,"incomplete recovery")
    for seat in range(1,count+1):
        expected=recorded[f"input-{seat}.csv"]
        if launch_info.get("snapshot"):
            expected=[r for r in expected if int(r["step"])<=index]
        base.require([{k:r[k] for k in ("step","action","value")} for r in events if int(r["seat"])==seat]
                     ==expected,"missing committed input")
    run=read(dest/"run.json")
    base.require("returncode" not in run and not launch_info["control"],"expected interrupted recording")
    log=(dest/"game.log").read_text(encoding="utf-8-sig",errors="replace")
    if launch_info.get("snapshot"):
        base.require(index<2520 and all((dest/path).read_text(encoding="ascii")==RECOVERY for path in recorded),
                     "snapshot input fixture")
        build=read(dest.parent/"Package-BuildInfo.json")
    else:
        build=read(dest.parent/"probe.json")
    regions=partition_queue(log,index)
    return dict(safe_step=index,positions=safe[index],consumed=events,recorded=recorded,partitions=regions,
        build=build,origins=base.read_table(data/"start.csv"),
        queue=[l for l in log.splitlines() if "queue" in l.lower()][-16:],
        **(dict(snapshot=checkpoint) if checkpoint else {}),
        absent=([] if checkpoint else ["simulation snapshot G17"])+
               ([] if regions else ["partition requests G21"])+["uncommitted tail"],
        wall_s=run["exit"]-run["launch"],cpu=cpu(dest),diagnostic_only=True)


def quality_errors(rows,pressure):
    expected=quality(pressure)
    size=4096 if pressure else 2048
    expected.update({"engine.windowMode":0,"r.Shadow.MaxResolution":size,"r.Shadow.MaxCSMResolution":size,
                     "r.ShadowQuality":5,"r.Shadow.CSM.MaxCascades":10})
    bad={key for key,value in expected.items() if rows.get(key)!=value}
    if rows.get("engine.dynamicStatus") not in (0,1):
        bad.add("dynamic resolution")
    for key in ("r.NGX.DLSS.Enable","r.Streamline.DLSSG.Enable","r.FidelityFX.FSR3.Enabled"):
        if rows.get(key,0)!=0:
            bad.add(key)
    return bad


def view_ok(draw,view,seat,seats):
    rect=((seat-1)*3840//seats,0,3840//seats,2160)
    return (tuple(int(draw[k]) for k in ("width","height"))==(3840,2160)
            and all(tuple(int(row[k]) for k in ("x","y","w","h"))==rect for row in (draw,view))
            and float(view["primary"])==float(view["secondary"])==1. and int(view["aa"])==2)


def analyze(dest,options,*,input_audit=None):
    data=dest/DATA
    log=(dest/"game.log").read_text(encoding="utf-8-sig")
    seats,pressure=options["seats"],options["pressure"]
    base.require("Creating D3D12 RHI with Max Feature Level SM6" in log and "PCD3D_SM6" in log and
        not re.search("Swapchain presentation try|Fatal error|Ensure condition failed|LogTemp: Error|Failed to compile Material",log)
        and log.count("RidgeReady scene=CollisionLab")==seats,"launch or presentation failure")
    base.require(read(dest/"run.json")["returncode"]==0,"bad exit")
    rows=lambda key:base.read_table(data/(key+".csv"))
    present=rows("present")
    t0=float(present[0]["begin"])
    first=next(i for i,r in enumerate(present) if float(r["begin"])-t0>=POLICY["warm_s"])
    start=float(present[first]["begin"])
    last=next((i for i,r in enumerate(present) if float(r["begin"])-start>=POLICY["duration_s"]),len(present)-1)
    end=float(present[last]["begin"])
    left,right=int(present[first]["frame"]),int(present[last]["frame"])
    def grouped(name):
        table=defaultdict(list)
        for r in rows(name):
            table[int(r["frame"])].append(r)
        return table
    views,draws=grouped("view"),grouped("draw")
    quality_by_frame=grouped("quality")
    settings={}
    bad=set()
    for frame,items in quality_by_frame.items():
        if 0<frame<=right:
            values={r["name"]:float(r["value"]) for r in items}
            bad.update(quality_errors(values,pressure))
            settings[frame]=values
    base.require(settings and all(frame in settings for frame in range((left+119)//120*120,right+1,120)),
                 "missing quality snapshots")
    steps=rows("step")
    origins={int(s["seat"]):float(s["origin"]) for s in rows("start")}
    base.require(set(origins)==set(range(1,seats+1)) and len(steps)%seats==0,"seat count")
    for i,r in enumerate(steps):
        base.require((int(r["step"]),int(r["seat"]))==(1+i//seats,1+i%seats),"commit gap")
    frames=[]
    for p in present[first:last+1]:
        key=int(p["frame"])
        base.require(0<float(p["begin"])<=float(p["end"]) and
                     len(draws[key])==len(views[key])==seats,"incomplete output "+str(key))
        step=int(draws[key][0]["step"])
        base.require(0<step<=len(steps)//seats,"no committed step")
        pos=[]
        for seat,(d,v) in enumerate(zip(draws[key],views[key],strict=True),1):
            base.require(int(d["seat"])==int(v["seat"])==seat and int(d["step"])==step,"seat clock")
            if not view_ok(d,v,seat,seats):
                bad.add("viewport or internal resolution")
            state=steps[(step-1)*seats+seat-1]
            base.require(int(state["frame"])<=key and float(state["time"])<=float(d["time"])<=float(p["begin"]),
                         "submission before draw")
            pos.append([float(state[k]) for k in "xyz"])
        frames.append(dict(ms=(float(p["begin"])-start)*1000,id=key,step=step,views=seats,position=pos,
                           reason="debug rate" if float(d["rate"])!=1 else None))
    signals=[]
    moving=options.get("moving",False)
    if any(f["reason"] for f in frames):
        bad.add("debug clock")
    stamps={int(p["frame"]):float(p["begin"]) for p in present}
    for seat in range(1,seats+1):
        consumed=[e for e in rows("input") if int(e["seat"])==seat]
        if input_audit:
            input_audit(dest,seat,origins[seat],consumed,draws)
        else:
            expected=base.read_table(dest/f"input-{seat}.csv")
            base.require((dest/f"input-{seat}.csv").read_text("ascii")==
                         (MOVING if moving else CONTROL if options.get("control") else base.INPUT),
                         "input content")
            base.require([{k:e[k] for k in ("step","action","value")} for e in consumed]==expected,"input consumption")
        for i,e in enumerate(consumed):
            step=int(e["step"])
            frame=int(e["frame"])
            committed=steps[(step-1)*seats+seat-1]
            base.require(all(e[k]==committed[k] for k in ("frame","time","seat","step"))
                         and (input_audit is not None or abs(float(e["event"])-origins[seat]-(step-.5)/120)<1e-7),"input timeline")
            d=draws[frame][-seats+seat-1]
            if int(d["step"])==step and float(d["alpha"])==0:
                frame+=1
            base.require(int(draws[frame][-seats+seat-1]["step"])>=step and stamps[frame]>=float(e["time"]),"feedback")
            signals.append(dict(seat=seat,event=i,step=step,frame=frame,capture=(float(e["event"])-start)*1000,
                consume=(float(e["time"])-start)*1000,feedback=(stamps[frame]-start)*1000))
    control=options.get("control",False)
    result=frame_report(frames,[e for e in signals if 0<=e["capture"]<=(end-start)*1000],seats,pressure,
                        latency_control=control or moving)
    if "UGameEngine::Tick.ViewportClosed" in log:
        result["reasons"].append("viewport closed")
    issues=set(result["status"])-{"pass"}
    if bad:
        issues.add("pending")
    pso=[line for line in log.splitlines() if "PSOPrecacheState" in line]
    cache=[l for l in log.splitlines() if "pipeline state disk cache" in l.lower()]
    blobs={p.name:p.stat().st_size for p in (dest/"Saved").glob("*.ushaderprecache")}
    if options.get("cold") and (not any(k.startswith("D3DDriverByteCodeBlob_") and v>0 for k,v in blobs.items())
                                or "Creating new Pipeline Library." not in log):
        issues.add("pending")
    # The fixed G11 input can end in a stationary state. Preserve this portion of
    # the window and explicitly quantify route coverage instead of trimming it.
    motion=[]
    for s in range(seats):
        points=[f["position"][s] for f in frames]
        distances=[math.dist(a,b) for a,b in zip(points,points[1:])]
        last_move=max((idx for idx,distance in enumerate(distances,1) if distance>0),default=0)
        changed=[0]+[i for i,distance in enumerate(distances,1) if distance>0]+[len(frames)-1]
        max_still=max(frames[j]["ms"]-frames[i]["ms"] for i,j in zip(changed,changed[1:]))
        if moving and max_still>=1000:
            issues.add("pending")
            result["reasons"].append("moving route stationary for a second")
        motion.append(dict(seat=s+1,path_including_resets_m=sum(distances)/100,max_still_ms=max_still,
            last_position_change_ms=frames[last_move]["ms"],
            still_tail_ms=frames[-1]["ms"]-frames[last_move]["ms"]))
    result.update(verdict(issues))
    run=read(dest/"run.json")
    result.update(bad_quality=sorted(bad),settings=next(iter(settings.values())),motion=motion,
        first_present_ms=(t0-run["launch"])*1000,first_commit_ms=(float(steps[0]["time"])-run["launch"])*1000,
        shader_jobs=sorted({s["shader.jobs"] for s in settings.values()}),
        pso_remaining=max(s["pso.remaining"] for s in settings.values()),pso_log_events=len(pso),
        pso_misses=sum("Missed" in l for l in pso),cache=cache,cache_files=blobs,cpu=cpu(dest),
        first=left,last=right,start=start,end=end,inputs=signals,
        endpoint=("fixture capture" if input_audit else "replay midpoint")+
                 " -> committed step -> first interpolated D3D12 submission, not scanout")
    return result


def overhead(dest):
    from test_contact_index import check_live_clock
    from perf_matrix import CLOCKS
    run=read(dest/"run.json")
    clock,_=check_live_clock(dest,CLOCKS,"real",2,run["launch"],run["exit"])
    raw=dest/"Saved/Reports/Tests/WorldData"
    steps=base.read_table(raw/"steps.csv")[:480]
    states=base.read_table(raw/"states.csv")[:960]
    frames=base.read_table(raw/"frames.csv")
    base.require(len(steps)==480 and len(states)==960 and int(frames[-1]["steps"])>=480,"observer samples")
    times=[float(r["draw_ms"]) for r in frames if 120<=int(r["steps"])<=480]
    first,=base.read_table(raw/"load.csv")
    return dict(clock=clock,first_draw_size=[int(first["width"]),int(first["height"])],
        steps=stats([float(r["us"]) for r in steps[120:]]),
        draw=stats([y-x for x,y in zip(times,times[1:])]),states=base.digest(str(states).encode()),cpu=cpu(dest))


def report(root,out,moving=False):
    from perf_judge import paired
    raw,errors,issues={},{},set()
    base.require(read(root/"schedule.json")==dict(schedule(moving)),"route schedule")
    for name,options in schedule(moving):
        dest=root/name
        try:
            base.require(not (root/(name+".error.json")).exists(),"failed launch")
            if name=="interrupted":
                result=recover(dest)
            elif options.get("overhead"):
                result=overhead(dest)
            else:
                result=analyze(dest,options)
                issues.update(set(result["status"])-{"pass"})
            raw[name]=result
            save(out/(name+".json"),result)
        except Exception as exc:
            errors[name]=repr(exc)
            issues.add("functional" if isinstance(exc,(ValueError,RuntimeError,AssertionError)) else "missing")
    cost={}
    if all(f"cost-{i}-{b}" in raw for i in range(6) for b in ("original","sample")):
        for i in range(6):
            if raw[f"cost-{i}-sample"]["clock"]!=raw[f"cost-{i}-original"]["clock"]:
                issues.add("pending")
                errors[f"cost-{i}"]="QPC precision changed"
            elif raw[f"cost-{i}-sample"]["states"]!=raw[f"cost-{i}-original"]["states"]:
                issues.add("functional")
                errors[f"cost-{i}"]="state mismatch"
        for key,metric in (("steps","us_p95"),("draw","frame_ms_p95")):
            cost[metric]=paired(*([raw[f"cost-{i}-{build}"][key]["p95"] for i in range(1,6)]
                                  for build in ("original","sample")),metric)
            if cost[metric]["legacy"]["over"]:
                issues.add("over_budget")
            if cost[metric]["legacy"]["noisy"]:
                issues.add("pending")
    groups={}
    for pressure in (False,True):
        for seats in (1,2):
            prefix=f"{'moving' if moving else 'real'}-{int(pressure)}-{seats}"
            batches=[]
            for offset in (0,6):
                rounds=[raw[f"{prefix}-{i}"] for i in range(offset+1,offset+6) if f"{prefix}-{i}" in raw]
                batch=route(rounds,pressure)
                issues.update(set(batch["status"])-{"pass"})
                batches.append(batch)
            if any("missing" in b["status"] for b in batches):
                issues.add("pending")
                errors[prefix]="incomplete A/A"
            if all("p95" in b for b in batches):
                for metric,floor in (("fps",0),("p95",.30)):
                    x,y=[b[metric] for b in batches]
                    limit=max(.05*x["median"],floor)
                    if max(x["spread"],y["spread"],abs(y["median"]-x["median"]))>limit:
                        issues.add("pending")
                        errors[prefix+"-"+metric]="unstable A/A"
            groups[prefix]=batches
    by_scope=defaultdict(list)
    table=[]
    for name,r in raw.items():
        if name.startswith(("real","moving")):
            scope="ordinary" if name.endswith(("-0","-6")) else "warm"
        else:
            scope=name.split("-")[0]
        by_scope[scope].append(dict(name=name,status=r.get("status",["recorded"])))
        if "fps" in r:
            s=r["intervals"]
            table.append(dict(run=name,scope=scope,code=r["code"],frames=s["n"],wall_ms=r["wall_ms"],fps=r["fps"],
                p95=s["p95"],p99=s["p99"],p999=s["p999"],maximum=s["maximum"],
                slow=r["over_fraction"],streak=r["longest_count"],streak_ms=r["longest_ms"],
                worst_frame=r["worst"]["id"],step=r["worst"]["step"],position_cm=r["worst"]["position"],
                drift_ms=r["max_drift_ms"],still_ms=max(v["max_still_ms"] for v in r["motion"]),
                first_present_ms=r["first_present_ms"],first_commit_ms=r["first_commit_ms"],
                shader_jobs=r["shader_jobs"],pso_remaining=r["pso_remaining"],pso_misses=r["pso_misses"],
                bad_quality=r["bad_quality"],reasons=r["reasons"],
                **r["cpu"]))
    if table:
        base.write_table(out/"routes.csv",table)
    return dict(**verdict(issues),measured=len(raw),errors=errors,observer_cost=cost,groups=groups,by_scope=by_scope,
                cpu_missing=sum(v["cpu"]["missing"] for v in raw.values()))
