"""G13 decisions. No rounding, trimming or CPU-dependent sample selection."""
from math import ceil, isfinite
from statistics import median, pstdev

from test_world_migration import ABSOLUTE, compare

VERSION = "G13.1"
BITS = dict(functional=1, over_budget=2, missing=4, pending=8, tool_error=16, below_target=32)
POLICY = dict(version=VERSION, pairs=5, reviews=1, absolute=ABSOLUTE, default_ms=.05,
              fractional=.05, hz=120, warm_s=10, duration_s=90, intervals=10000,
              p99_ms=12.5, p999_ms=16.67, stall_ms=50, slow_run=6,
              drift_ms=50, input_count=30, consume_p95_ms=1000/60, feedback_p95_ms=1000/20,
              algorithm="nearest rank, inclusive first crossing of wall end; statistics.median across launches")


def verdict(issues):
    statuses = sorted(set(issues))
    return dict(status=statuses or ["pass"], code=sum(BITS[k] for k in statuses))


def stats(sample):
    s = sorted(sample)
    if not s or not all(map(isfinite, s)):
        raise ValueError("empty or invalid samples")
    return dict(n=len(s), low=s[0], median=median(s), high=s[-1], spread=s[-1]-s[0],
                sd=pstdev(s), p95=s[ceil(.95*len(s))-1], p99=s[ceil(.99*len(s))-1],
                p999=s[ceil(.999*len(s))-1], maximum=s[-1])


def paired(a, b, metric):
    if len(a) != POLICY["pairs"] or len(a) != len(b):
        raise ValueError("incomplete pairs")
    x, y = stats(a), stats(b)
    diffs = [j-i for i, j in zip(a,b,strict=True)]
    d = stats(diffs)
    old = compare(dict(x,n="5"),dict(y,n="5"),metric)
    delta = y["median"]-x["median"]
    limit = max(.05*x["median"],ABSOLUTE.get(metric,.05))
    # Conservative observable envelope, not a confidence interval.
    noise = max(abs(d["low"]),abs(d["high"]),abs(delta),x["spread"],y["spread"])
    return dict(a=a,b=b,paired=diffs,left=x,right=y,difference=d,delta=delta,tolerance=limit,
                relative=delta/x["median"] if x["median"] else None, envelope=noise,legacy=old)


def judge(controls, comparisons):
    """Both batches remain binding. Failure in either is always exposed."""
    if len(controls) != 2 or len(comparisons) != 2:
        return verdict(["missing"])
    radius = max(r["envelope"] for r in controls)
    stable = all(radius <= r["tolerance"] and ("second_control" not in r or
                 r["second_control"]["envelope"]<=r["second_control"]["tolerance"]) for r in controls)
    flags = [r["legacy"]["over"] for r in comparisons]
    uncertain = not stable or any(abs(r["delta"]-r["tolerance"]) <= radius or
                                  r["legacy"]["noisy"] for r in comparisons)
    issues = []
    if any(flags):
        issues.append("over_budget")
    if uncertain or len(set(flags)) > 1:
        issues.append("pending")
    return dict(**verdict(issues), noise=radius, aa_stable=stable, reviews=1,
                resolution=max(radius,*(r["difference"]["spread"] for r in comparisons)),
                observed_over=flags, regression=all(flags) and not uncertain)


def frame_report(frames, inputs, seats, pressure=False, *, latency_control=True):
    """Frames are complete output submissions, including all views. Times in ms."""
    problems, reasons = set(), []
    def flag(issue, reason):
        problems.add(issue)
        reasons.append(reason)
    if len(frames)<2:
        return dict(**verdict(["missing"]),reasons=["frames"])
    gaps, pauses = [], []
    worst = streak = 0
    longest = elapsed = 0.
    stop = origin = frames[0]["ms"]
    step = frames[0]["step"]
    drift = 0.
    for index, f in enumerate(frames[1:],1):
        prev = frames[index-1]
        dt = f["ms"]-prev["ms"]
        if not isfinite(dt) or dt<=0 or f["id"]!=prev["id"]+1 or f["step"]<prev["step"] or f["views"]!=seats:
            flag("missing","frame continuity or seat count")
            break
        gaps.append(dt)
        if dt*120 > 1000:
            streak += 1
            elapsed += dt
            worst, longest = max(worst,streak),max(longest,elapsed)
        else:
            streak = elapsed = 0
        if f["step"]!=prev["step"]:
            stop=f["ms"]
        if dt>POLICY["stall_ms"] or f["ms"]-stop>POLICY["stall_ms"]:
            # No attribution by ambient CPU or post-hoc deletion.
            reason=f.get("reason") or ("simulation stopped" if f["ms"]-stop>50 else "unattributed stall")
            pauses.append(dict(frame=f["id"],step=f["step"],ms=f["ms"],gap=dt,reason=reason,position=f.get("position")))
        drift=max(drift,abs((f["step"]-step)*1000/120-(f["ms"]-origin)))
    if not gaps:
        return dict(**verdict(["missing"]),reasons=reasons)
    duration=frames[len(gaps)]["ms"]-origin
    fps=len(gaps)*1000/duration
    s=stats(gaps)
    if duration < POLICY["duration_s"]*1000 or len(gaps)<POLICY["intervals"]:
        flag("missing","window or sample floor")
    if pauses or drift>POLICY["drift_ms"]:
        flag("below_target","stall or simulation drift")
    if not pressure and (s["p99"]>POLICY["p99_ms"] or s["p999"]>POLICY["p999_ms"] or worst>=POLICY["slow_run"]):
        flag("below_target","tail or sustained slow frames")
    latencies={}
    for seat in range(1,seats+1) if latency_control else ():
        events=[e for e in inputs if e["seat"]==seat]
        if len(events)<POLICY["input_count"] or len(set(e["event"] for e in events))!=len(events):
            flag("missing",f"seat {seat} inputs")
        if events:
            consume=stats([e["consume"]-e["capture"] for e in events])
            feedback=stats([e["feedback"]-e["capture"] for e in events])
            if any(not e["capture"]<=e["consume"]<=e["feedback"] for e in events):
                flag("functional","input order")
            if consume["p95"]>POLICY["consume_p95_ms"] or feedback["p95"]>POLICY["feedback_p95_ms"]:
                flag("below_target",f"seat {seat} latency")
            latencies[seat]=dict(consume=consume,feedback=feedback)
    return dict(**verdict(problems),reasons=reasons,intervals=s,fps=fps,wall_ms=duration,
                over_fraction=sum(x*120>1000 for x in gaps)/len(gaps),longest_count=worst,
                longest_ms=longest,worst=frames[gaps.index(max(gaps))+1],pauses=pauses,
                max_drift_ms=drift,latencies=latencies,pressure=pressure,
                meets_rate=fps>=120 and s["p95"]*120<=1000)


def route(rounds, pressure):
    issues={s for r in rounds for s in r["status"] if s!="pass"}
    if len(rounds)!=5 or any("fps" not in r for r in rounds) or "missing" in issues:
        return verdict(issues|{"missing"})
    fps=stats([r["fps"] for r in rounds])
    p95=stats([r["intervals"]["p95"] for r in rounds])
    if not pressure and (fps["median"]<120 or p95["median"]*120>1000):
        issues.add("below_target")
    return dict(**verdict(issues),fps=fps,p95=p95)
