"""G14 offline attribution from the repository root. Keeps each comparison's actual reference."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_matrix as m
from perf_judge import judge, stats, POLICY
from test_world_baseline import ROOT, digest, require, read_table, write_table, measure

G13 = m.REPORTS.parent / "Performance/G13"
G11 = m.G11
PHASES = ("Pairs", "Confirm") + m.PHASES
SCOPE = {
    "read_ms": ("每次装配", "SceneCatalog.cpp / RuntimeMessages.cpp / ObjectTrialTests.cpp", "读取含目录和物理文件。核对相同文件摘要、读次数和文件调用栈。"),
    "parse_ms": ("每次装配", "SceneCatalog.cpp / RuntimeMessages.cpp / ObjectTrialTests.cpp", "解析计时含公共消息。核对各自解析函数和临时存储调用栈。"),
    "reference_ms": ("每次装配", "ObjectAssembly.h / ObjectTrialJson.cpp", "核对定义查找、去重与分配栈。"),
    "convert_ms": ("每次装配", "RidgeScenes.cpp / RideBaseline.cpp", "转换为父计时扣除读取、解析、引用、索引后的余量。分解剩余变换和校验工作。"),
    "index_ms": ("每次装配", "ContactScene.cpp / ObjectAssembly.h", "单独查 AddBody 内存增长、支撑面预计算与桶插入。"),
    "mesh_ms": ("每次装配", "ObjectDisplay.cpp Models", "核对相同资源路径与加载次数，分开记录 LoadObject 及 I/O 等待。"),
    "create_ms": ("每次装配", "ObjectDisplay.cpp Build", "显示创建已扣除网格加载。核对相同实例数、组件注册、批量添加与等待。"),
    "messages_ms": ("每次装配", "RidgeScenes.cpp / RideBaseline.cpp", "合计含索引。用同轮五项的原值核对总差，再定位单一调用。"),
    "us_p95": ("每固定步", "RidgeGameMode.cpp AdvanceRiders / RideBaseline.cpp", "核对每席逐步轨迹、查询、分配和实际慢步调用栈。"),
    "frame_ms_p95": ("每显示帧", "RideBaseline.cpp OnEndDraw", "离屏绘制间隔需关联帧内步数与调度等待，不能推断实机呈现。"),
    "draw_ms": ("首帧", "RideBaseline.cpp OnEndDraw", "核对首帧前的加载与绘制等待。"),
    "ready_ms": ("首次可操控", "RidgeGameMode.cpp BeginRidePrototype", "对齐启动至 Ready 的工作量及等待时间。"),
    "peak_mib": ("进程峰值", "RideBaseline.cpp Finish", "对齐完整进程的峰值分配和释放位置。"),
    "steady_mib": ("稳态工作集", "RideBaseline.cpp OnEndDraw", "对齐工作集采样点和存活分配。"),
}
KEY = ("load", "pair", "metric")


def rel(p):
    return p.resolve().relative_to(ROOT).as_posix()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def key(r):
    return tuple(r[k] for k in KEY)


def index(rows):
    out = {key(r): r for r in rows}
    require(len(out) == len(rows), "duplicate key")
    return out


def verify_samples(folder, summary, phase, identity, events, launches):
    seq = list(m.sequence(phase if phase in m.PHASES else "AB"))
    items = read_table(summary / "runs.csv")
    keys = [f"{r['case']}-{r['seats']}-{r['iteration']}-{r['variant']}" for r in items]
    require(keys == seq and len(seq) == 300, f"missing or misordered runs {folder}")
    for filename in ["input-1.csv", "input-2.csv"] + [f"{case}-inputs.csv" for case in ("empty", "real", "uniform", "dense")]:
        require((folder / filename).read_bytes() == (G11 / "Pairs" / filename).read_bytes(), filename)
    for name, r in zip(keys, items, strict=True):
        where = folder / name
        tag = r["variant"]
        build = identity[tag[0]]
        if phase in m.PHASES:
            header = read(folder / (name + ".json"))
            require(header["version"] == build and header["order"] == len(launches) % 300 + 1, name)
        require((where / "command.txt").is_file(), name)
        values, data = measure(where, r["case"], int(r["seats"]), int(r["iteration"]),
                               {"real": 29, "empty": 0}.get(r["case"], 10000),
                               (where / "game.log").read_text(encoding="utf-8-sig"), events_dir=events)
        for k in ("frame_ms", "us"):
            values[k + "_p95"] = stats(data[k])["p95"]
        for k in m.METRICS:
            require(values[k] == float(r[k]), (name, k, values[k], r[k]))
        for k in ("events_sha", "states_sha"):
            require(values[k] == r[k], (name, k))
        require(float(r["allocations"]) == sum(data["alloc_calls"]), name)
        launches.append(dict(phase=phase, name=name, version=build, cache=r["cache"], raw=rel(where),
                             command=rel(where / "command.txt"), allocations=r["allocations"],
                             native=r["native_sha"], queries=r["queries_sha"],
                             **{k: r[k] for k in m.METRICS}))
    return dict(zip(keys, items, strict=True))


def rebuild(tables, k):
    load, pair, metric = k
    left, right = pair.split("-")
    def sample(phase, labels):
        return m.compare_rows(tables[phase], load, labels, metric)
    aa = []
    for phase in m.PHASES[:2]:
        a = sample(phase, "O" + left[1] + "-N" + left[1])
        if left[1] != right[1]:
            b = sample(phase, "O" + right[1] + "-N" + right[1])
            a["second_control"] = b
            a["envelope"] += b["envelope"]
        aa.append(a)
    ab = [sample(phase, pair) for phase in m.PHASES[2:]]
    return dict(zip(KEY, k), aa=aa, ab=ab, **judge(aa, ab))


def diagnose(item):
    k = key(item)
    cadence, source, focus = SCOPE[k[2]]
    if k[1:] == ("NC-ND", "index_ms"):
        focus = ("C、D 的 Json 和 Shared 均经 Reserve、Place、AddBody。索引不读编码类型。"
                 "核对同序几何后分解 AddBody 中数组增长、面预计算、桶插入与等待。")
    if k[1:] == ("NB-ND", "messages_ms"):
        focus = ("B 直接读取展开 PB。D 含目录、块校验与模板装配。分离读取与转换，"
                 "在总计含索引的原窗口中验证单项贡献。")
    if k[1:] == ("OB-NB", "parse_ms"):
        focus = ("B 是测试用展开 PB，解析计时还含公共消息。分离 ReadMessage<Expanded> 和公共解析栈，"
                 "不可推断正式分块 PB 回退。")
    flags = item["observed_over"]
    reasons = []
    if not item["aa_stable"]:
        reasons.append("两轮同版校准未同时稳定")
    for phase, batch in zip(m.PHASES[2:], item["ab"], strict=True):
        if batch["legacy"]["noisy"]:
            reasons.append(phase + " 单侧极差超容差")
        if abs(batch["delta"] - batch["tolerance"]) <= item["noise"]:
            reasons.append(phase + " 距阈值未超同版噪声")
    if flags[0] != flags[1]:
        reasons.append("两轮超限结论不同")
    require(bool(reasons) == ("pending" in item["status"]), k)
    if not reasons:
        reasons.append("两批稳定回退，须独立定位并修复" if item["regression"] else "本对照未见显著回退，历史判定保留")
    return dict(cadence=cadence, source=source, reason="。".join(reasons), check=focus,
                gate="同源同配置，AA 与 AAReview 均稳定，AB 与 ABReview 无超幅波动，差值与门限的距离大于同版噪声，结论一致。保留全部超限位。")


def analyze(raw, report, out):
    require(m.historical() == "P7 68/18, G11 700/7+27", "history")
    legacy = index(read_table(G11 / "open.csv"))
    original = index(read_table(G13 / "Final-Compare01/followup.csv"))
    require(len(legacy) == 34 and len(original) == 49 and legacy.keys() <= original.keys(), "history coverage")
    official = index(read(report / "comparisons.json"))
    require(len(official) == 700, "incomplete decisions")
    result_path = (raw if report == raw / "Report" else report) / "result.json"
    result = read(result_path)
    setup = read(raw / "setup.json")
    require(setup["policy"] == POLICY and setup["window"] == [121,480] and setup["mode"] == "compare", "policy")
    require(setup["seed"] == m.base.SEED and setup["input"] == m.base.INPUT, "fixture")
    is_g13 = raw == (G13 / "Compare01").resolve()
    tables, versions, launches = {}, {}, []
    with TemporaryDirectory(dir=out) as scratch:
        for phase in PHASES:
            history = phase in PHASES[:2]
            folder = G11 / phase if history else raw / phase
            source = folder if history else raw
            versions[phase] = {}
            for t in "ON":
                info = read(source / (t + "-BuildInfo.json"))
                if history or is_g13:
                    require(info == read(G11 / "Pairs" / (t + "-BuildInfo.json")), phase)
                if not history:
                    require(info == read(source / (t + "-after-BuildInfo.json")), phase)
                versions[phase][t] = info["Version"]
            if phase.startswith("AA"):
                versions[phase]["O"] = versions[phase]["N"]
            tables[phase] = verify_samples(folder, folder if history else report / phase,
                                           phase, versions[phase], Path(scratch), launches)
    write_table(out / "launches.csv", launches)
    decisions = {k: rebuild(tables, k) for k in official}
    for k in decisions:
        require(decisions[k] == official[k], f"decision mismatch {k}")
    targets = set(original) | {k for k, d in decisions.items() if "over_budget" in d["status"]}
    records, pairs = [], []
    for k, d in decisions.items():
        if k not in targets:
            continue
        load, labels, metric = k
        case, seats = load.split("-")
        left, right = labels.split("-")
        old = legacy.get(k, {})
        ref = versions["AB"][left[0]]
        candidate = versions["AB"][right[0]]
        row = dict(zip(KEY, k), G11=old.get("result", ""), G13_flags=original.get(k, {}).get("review", ""),
                   G11_G13_left=versions["Pairs"][left[0]], G11_G13_right=versions["Pairs"][right[0]],
                   left_version=ref, right_version=candidate,
                   kind="跨版本" if left[0] == "O" else "候选内表示",
                   input=" + ".join(rel(raw / "AB" / f"input-{seat}.csv") for seat in range(1, int(seats)+1)),
                   fixture=rel(raw / "AB" / (case + "-inputs.csv")), seed=setup["seed"],
                   raw=rel(raw), original=rel(G11), evidence_id=f"{load}/{labels}/{metric}",
                   status=" ".join(d["status"]), code=d["code"], regression=d["regression"],
                   noise=d["noise"], resolution=d["resolution"], aa_stable=d["aa_stable"],
                   **diagnose(d))
        for phase in PHASES:
            if phase in PHASES[:2] and not old:
                continue
            # G11 and AB use the requested pair. AA uses O/N separately for each representation.
            variants = ["O" + v + "-N" + v for v in dict.fromkeys((left[1], right[1]))] if phase.startswith("AA") else [labels]
            folder = G11 / phase if phase in PHASES[:2] else raw / phase
            for p in variants:
                a, b = p.split("-")
                sample = m.compare_rows(tables[phase], load, p, metric)
                if phase in PHASES[:2]:
                    require(all(str(v) == old[phase.lower() + "_" + field] for field, v in sample["legacy"].items()
                                if field != "metric"), k)
                def launch(tag, n):
                    return f"{load}-{n}-{tag}"
                va = versions[phase][a[0]]
                vb = versions[phase][b[0]]
                pairs.append(dict(evidence_id=row["evidence_id"], phase=phase, pair=p, left_version=va, right_version=vb,
                                  left_0=tables[phase][launch(a, 0)][metric], right_0=tables[phase][launch(b, 0)][metric],
                                  left=sample["a"], right=sample["b"], paired=sample["paired"],
                                  delta=sample["delta"], tolerance=sample["tolerance"], spread_a=sample["left"]["spread"],
                                  spread_b=sample["right"]["spread"], envelope=sample["envelope"],
                                  noisy=sample["legacy"]["noisy"], over=sample["legacy"]["over"],
                                  raw_left=rel(folder / launch(a, "{n}")), raw_right=rel(folder / launch(b, "{n}"))))
                if phase.startswith("AB"):
                    for field in ("delta", "tolerance"):
                        row[phase + "_" + field] = sample[field]
                    row[phase + "_over"] = sample["legacy"]["over"]
        records.append(row)
    write_table(out / "handoff.csv", records)
    write_table(out / "pairs.csv", pairs)
    counts = Counter(x for d in decisions.values() for x in d["status"])
    require(counts == result["counts"], "result counts")
    summary = dict(policy=POLICY, raw=rel(raw), report=rel(report), original_code=result["code"],
                   original_status=result["status"], versions=versions, G11=len(legacy),
                   G11_both=sum(int(r["both_over"]) for r in legacy.values()), G13=len(original),
                   recomputed=len(decisions), counts=counts, launches=len(launches),
                   handoff=len(records), pair_rows=len(pairs), stable_regressions=[k for k,d in decisions.items() if d["regression"]],
                   both_over=[k for k,d in decisions.items() if all(d["observed_over"])],
                   hashes={rel(p):digest(p.read_bytes()) for p in [*out.glob("*.csv"), Path(__file__),
                       G11/"open.csv", raw/"setup.json", report/"comparisons.json", result_path,
                       ROOT/"Scripts/Validation/perf_judge.py", ROOT/"Scripts/Validation/perf_matrix.py"]})
    if is_g13:
        require(summary["original_code"] == 11 and len(records) == 49 and len(summary["both_over"]) == 5, summary)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(len(launches), "raw launches verified;", counts, "handoff", len(records),
          "stable regressions", summary["stable_regressions"], "retained exit", summary["original_code"])
    return result["code"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--raw", type=Path, default=G13 / "Compare01")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    raw = args.raw.resolve()
    report = args.report or (G13 / "Final-Compare01" if raw == (G13 / "Compare01").resolve() else raw / "Report")
    args.out.mkdir(parents=True, exist_ok=False)
    sys.exit(analyze(raw, report.resolve(), args.out))
