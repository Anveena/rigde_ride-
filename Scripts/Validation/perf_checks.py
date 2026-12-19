"""No live game or system-wide load changes. Keep every counterexample."""
import sys
import json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from perf_judge import paired, judge, frame_report, route, verdict, POLICY
from perf_matrix import historical
from perf_rules import save


def checks():
    from perf_live import quality, quality_errors, view_ok
    from perf_stress import flags, validate_frame_steps
    from perf_matrix import sequence, reference_group, ORIGINAL, G11, base
    results={}
    def test(label, ok):
        if not ok:
            raise AssertionError(label)
        results[label]=True
    test(historical(),True)
    historic=base.read_json(ORIGINAL/"old-BuildInfo.json")
    direct=base.read_json(G11/"Pairs/N-BuildInfo.json")
    test("frozen reference controls",reference_group(historic)=="P6Matrix601" and
         reference_group(direct)=="P7Matrix704")
    try:
        reference_group(dict(direct,Files={}))
    except ValueError:
        test("reject altered inventory",True)
    else:
        raise AssertionError("unknown inventory accepted")
    flat=[10.]*5
    def cmp(values):
        return paired(flat, values, "read_ms")
    steady=cmp(flat)
    volatile=cmp([6,14,10,6,14])
    regression=cmp([11.]*5)
    spike=cmp([10,10,19,10,10])
    for aa,ab,expected,label in [
            (steady,steady,0,"stable"),(volatile,steady,8,"40% swing"),
            (steady,regression,2,"repeat regression"),(steady,spike,8,"retain isolated preemption"),
            (cmp([10.2]*5),cmp([10.4]*5),8,"threshold intersects noise")]:
        test(label,judge([aa]*2,[ab]*2)["code"]==expected)
    test("review retains failure",judge([steady]*2,[regression,steady])["code"]==10)
    test("missing pairs",judge([steady],[])["code"]==4)
    test("unrounded threshold",cmp([10.50000001]*5)["legacy"]["over"] and not cmp([10.5]*5)["legacy"]["over"])
    inputs=[dict(seat=seat,event=i,capture=i*500,consume=i*500+5,feedback=i*500+20)
            for seat in (1,2) for i in range(30)]
    def frames(gaps, stop=False,external=False):
        samples=[]
        t=0
        for i,d in enumerate([0]+gaps):
            t+=d
            samples.append(dict(ms=t,id=i,step=0 if stop else int(t*.12),views=2,
                                reason="external control" if external else None))
        return samples
    good=frames([8]*11250)
    baseline=frame_report(good,inputs,2)
    test("two-seat control",route([baseline]*5,False)["code"]==0)
    stall=frame_report(frames([7.9]*7499+[757.9]),inputs,2)
    test("125 FPS stall",abs(stall["fps"]-125)<1e-8 and stall["code"]&32 and stall["pauses"])
    test("external stall retained",frame_report(frames([8]*11250+[80],external=True),inputs,2)["code"]&32)
    test("simulation stopped",frame_report(frames([8]*11250,True),inputs,2)["code"]&32)
    slow=frame_report(frames([8]*11250+[10]*6),inputs,2)
    test("six slow frames",slow["code"]==32 and slow["longest_count"]==6)
    test("round veto",route([baseline]*4+[slow],False)["code"]==32)
    test("seat missing",frame_report(good,inputs[:30],2)["code"]==4)
    test("frame missing",frame_report(good[:5]+good[6:],inputs,2)["code"]&4)
    test("short window",frame_report(good[:-1],inputs,2)["code"]&4)
    short=frame_report(good[:-1],inputs,2)
    invalid=route([baseline]*4+[short],False)
    test("no median with truncated round",invalid["code"]==4 and "fps" not in invalid)
    test("raw fps boundary",route([dict(baseline,fps=119.9999999)]*5,False)["code"]==32)
    test("raw p95 boundary",route([dict(baseline,intervals=dict(p95=1000/120+1e-10))]*5,False)["code"]==32)
    test("independent failures",verdict(["functional","missing","pending","tool_error","over_budget"])["code"]==31)
    row=dict(p95_us=100.0000001,budget_us=100,allocations=0,parses=0,mesh_loads=0,returncode=0)
    test("exit zero, raw P95 over budget",flags(row)=={"over_budget"})
    test("exit zero, allocation",flags(dict(row,p95_us=100,allocations=1))=={"functional"})
    try:
        validate_frame_steps([dict(step=k) for k in range(0,480,4) if k!=124],"single")
    except Exception as exc:
        test("exit zero, missing draw","frame gap" in str(exc))
    else:
        raise AssertionError("missing draw accepted")
    try:
        paired(flat,flat[:-1],"us_p95")
    except ValueError:
        test("exit zero, incomplete pair",True)
    else:
        raise AssertionError("missing partner accepted")
    settings=quality(False)
    settings.update({"engine.windowMode":0,"engine.dynamicStatus":1,"r.Shadow.MaxResolution":2048,
                     "r.Shadow.MaxCSMResolution":2048,"r.ShadowQuality":5,"r.Shadow.CSM.MaxCascades":10})
    test("quality mismatch",not quality_errors(settings,False) and "sg.ShadowQuality" in quality_errors(settings,True))
    view=dict(x=1920,y=0,w=1920,h=2160,width=3840,height=2160,primary=1,secondary=1,aa=2)
    test("internal scale mismatch",view_ok(view,view,2,2) and not view_ok(view,dict(view,primary=.75),2,2))
    test("split missing side",not view_ok(view,dict(view,x=0),2,2))
    test("balanced reversal",all(list(sequence("AA"))[i:i+10]==list(reversed(list(sequence("AAReview"))[i:i+10]))
                                 for i in range(0,300,10)))
    frozen=json.loads(json.dumps([regression,steady]))
    again=[paired(r["a"],r["b"],r["legacy"]["metric"]) for r in frozen]
    test("exact replay",again==frozen and judge([steady]*2,again)["code"]==10)
    control=cmp(flat)
    control["second_control"]=volatile
    test("both representations stable independently",judge([control]*2,[steady]*2)["code"]==8)
    return dict(policy=POLICY,tests=results)


if __name__=="__main__":
    result=checks()
    save(Path(sys.argv[1]),result)
    print("PASS",len(result["tests"]))
