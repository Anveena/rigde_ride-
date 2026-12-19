"""P00-G13 immutable historical controls. No launches or changes to source reports."""
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfile
from statistics import median
import sys

sys.path.insert(0, str(Path("Scripts/Validation").resolve()))
import test_world_baseline as base
from test_world_baseline import read_table, write_table, require
from test_world_migration import REPORTS, compare

G11 = REPORTS / "G11/Run01"
G10 = REPORTS / "G10/Run01/StepG1002"
P7 = REPORTS / "P7/Run01/Followup01"
TOOLS = base.ROOT / "Scripts/Validation"


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def packages(out, dev, pkg, ref, rollback):
    records = []
    original = base.reference_build()
    for tag, path, version, control in (
        ("dev", dev, "StepG1002", "Pairs/N"),
        ("0027", pkg, "StepG1002", "Pairs/N"),
        ("0025", ref, "WorldP601", "Pairs/O"),
        ("0026", rollback, "WorldP704", "Base/before"),
    ):
        expected = base.read_json(G11 / (control + "-BuildInfo.json"))
        require(expected["Version"] == version and expected == base.read_json(path / "BuildInfo.json"), tag)
        base.check_build(path, out, tag)
        base.compare_maps(path, original, expected)
        records.append(dict(role=tag, path=str(path.resolve()), version=version, files=len(expected["Files"]),
                            sha256=sha(path / "BuildInfo.json")))
    write_table(out / "packages.csv", records)

    # Include the runtime DLLs and launcher beyond the twenty BuildInfo entries.
    def inventory(root):
        require(not root.is_symlink() and not root.is_junction(), root)
        names = set()
        for p in root.rglob("*"):
            if {"Profile", "Saved"} & set(p.relative_to(root).parts):
                continue
            require(not p.is_symlink() and not p.is_junction(), p)
            if p.is_file():
                names.add(p.relative_to(root).as_posix())
        return names

    files = read_table(G11 / "delivery-files.csv")
    names = {r["file"] for r in files}
    require(len(names) == len(files) == 72 and inventory(dev) == names
            and inventory(pkg) == names | {"测试说明.md"}, "G11 delivery inventory")
    for row in files:
        name = row["file"]
        a, b = dev / name, pkg / name
        require(not a.samefile(b) and b.stat().st_nlink == 1, name)
        require(sha(a).upper() == row["candidate"] and sha(b).upper() == row["delivered"], name)
        require((row["candidate"] != row["delivered"]) == (name == "Start-Game.ps1"), name)
    copyfile(pkg / "Start-Game.ps1", out / "0027-launcher.txt")
    copyfile(dev / "Start-Game.ps1", out / "dev-launcher.txt")


def collect(out, maps):
    def retain(root, folder, *patterns):
        for pattern in patterns:
            paths = [p for p in root.glob(pattern) if p.is_file()]
            require(paths, str(root / pattern))
            for p in paths:
                dest = out / folder / p.relative_to(root)
                dest.parent.mkdir(parents=True, exist_ok=True)
                copyfile(p, dest)

    retain(G11, "G11", "*.csv", "G11.md", "CandidateReport.log", "RepeatReport.log",
           "diagnose.log", "diagnose.py", "paired.py", "compare.py", "conclusions.py")
    for batch in ("Pairs", "Confirm", "Base", "Candidate", "Repeat"):
        retain(G11, "G11", batch + "/*.csv", batch + "/*-BuildInfo.json", batch + "/machine.txt")
        for seat in (1, 2):
            require((G11 / batch / f"input-{seat}.csv").read_text("ascii") == base.INPUT, batch)
    retain(P7, "P7", "*.csv", "*-BuildInfo.json")
    retain(REPORTS / "P0/P7Baseline704", "P7", "fixtures.csv")
    retain(G10, "G10", "G10.md", "Alpes.log", "alpes-*.csv")
    retain(G10.parent, "G10", "alpes*.py", "predictions.py")
    for batch in ("Alpes", "AlpesFrames"):
        retain(G10, "G10", batch + "/*.csv", batch + "/*-BuildInfo.json", batch + "/*/game.log",
               batch + "/*/command.txt", batch + "/*/Saved/Reports/Tests/WorldData/*.csv",
               batch + "/*/Saved/Reports/Tests/Ride/*/inputs.csv")
    retain(TOOLS, "Tools", "test_world_baseline.py", "test_world_trial.py", "test_world_scale.py",
           "test_world_migration.py", "report_world_scale.py", "Fixtures/World/*")
    retain(base.ROOT / "Scripts/Build", "Tools", "world_messages.py", "world_objects.py")
    prior = {Path(r["path"]).name: r["sha256"] for r in read_table(G11 / "Pairs/sources.csv")}
    for name in ("test_world_migration.py", "report_world_scale.py"):
        require(sha(out / "Tools" / name) == prior[name], "G11 comparator changed: " + name)

    # The temporary installed worlds no longer exist. Keep one copy per payload,
    # prove it against the registered digest and keep the paired observations.
    fixed = read_table(out / "P7/fixtures.csv")
    for case in base.CASES:
        target = out / "Inputs" / case
        target.mkdir(parents=True)
        blobs, meta = base.fixture(case, maps, target)
        rows = [r for r in fixed if r["case"] == case]
        require({r["file"]: r["sha256"] for r in rows if r["sha256"] != "absent"} ==
                {name: base.digest(data) for name, data in blobs.items()}, case)
        for name, data in blobs.items():
            (target / name).write_bytes(data)
        variants = read_table(G11 / "Pairs" / (case + "-inputs.csv"))
        require([r["variant"] for r in variants] == list("ABCD"), case)
        for row in variants:
            require(row["placement_sha"] == meta["placement_sha"] == sha(target / "Objects.json"), case)
            raw = G11 / "Pairs" / (case + "-1-0-N" + row["variant"]) / "Saved/Temp/ObjectTrial"
            for pair in row["digests"].split():
                name, expected = pair.split("=")
                require(sha(raw / name) == expected, name)
                copyfile(raw / name, target / name)

    for batch in ("Base", "Candidate"):
        for row in read_table(G11 / "scale-checks.csv"):
            run = row["run"]
            old = G11 / batch / run
            retain(old, "G11/" + batch + "/" + run, "Saved/scale-steps.csv")
            if row["strict_match"] == "0":
                retain(old, "G11/" + batch + "/" + run, "command.txt")
    for batch in ("Pairs", "Confirm"):
        folders = {r["load"] + "-" + str(i) + "-" + side for r in read_table(G11 / "open.csv")
                   for i in range(6) for side in r["pair"].split("-")}
        for run in sorted(folders):
            retain(G11 / batch / run, "G11/" + batch + "/" + run, "command.txt", "events.txt",
                   "Saved/Reports/Tests/WorldData/*.csv")


def recheck(folder, filename, size):
    """Reapply the original five-run comparator to all registered groups in order."""
    runs = read_table(folder / "runs.csv")
    lookup = {(r["case"] + "-" + r["seats"], int(r["iteration"]), r["variant"]): r for r in runs}
    order = [v + k for k in "ABCDR" for v in "NO"]
    require(len(runs) == 300 and list(lookup) == [
        (case, i, tag) for case in ("empty-1", "real-1", "real-2", "uniform-1", "dense-1")
        for i in range(6) for tag in (order if i % 2 == 0 else reversed(order))], folder)
    rows = read_table(folder / filename)
    result = {}
    for row in rows:
        def sample(tag):
            values = [float(lookup[row["load"], i, tag][row["metric"]]) for i in range(1, 6)]
            return dict(n="5", median=median(values), low=min(values), high=max(values))
        a, b = row["pair"].split("-")
        observed = compare(sample(a), sample(b), row["metric"])
        require(all(str(v) == row[k] for k, v in observed.items()), str(row))
        key = tuple(row[k] for k in ("source", "load", "pair", "metric"))
        result[key] = observed["over"]
    require(len(result) == len(rows) == size, folder)
    return result


def verify(out: Path):
    """Read-only. Reproduce the failures without accessing any game installation."""
    manifest = read_table(out / "manifest.csv")
    for row in manifest:
        require(sha(out / row["file"]) == row["sha256"], row["file"])
    require(sha(out / "Tools/test_world_migration.py") == sha(TOOLS / "test_world_migration.py"),
            "restore the archived comparator in an isolated checkout")
    require(sum(recheck(out / "P7", "outliers.csv", 68).values()) == 18, "P7 original failures")
    root = out / "G11"
    a, b = (recheck(root / phase, "all.csv", 700) for phase in ("Pairs", "Confirm"))
    opened = {tuple(r[k] for k in ("source", "load", "pair", "metric")): int(r["both_over"])
              for r in read_table(root / "open.csv")}
    require(a.keys() == b.keys() and opened == {k: a[k] & b[k] for k in a if a[k] or b[k]}
            and len(opened) == 34 and sum(opened.values()) == 7, "G11 unresolved")
    changes = []
    checks = read_table(root / "scale-checks.csv")
    require(len(checks) == len({r["run"] for r in checks}) == 105, "scale matrix")
    for row in checks:
        run = row["run"]
        old, new = (read_table(root / phase / run / "Saved/scale-steps.csv") for phase in ("Base", "Candidate"))
        require(len(old) == len(new) == 480, run)
        for x, y in zip(old, new, strict=True):
            fields = [k for k in x if k != "us" and x[k] != y[k]]
            if fields:
                require(fields == ["hits", "misses"] and int(x["step"]) <= 120, run)
                changes.append(dict(run=run, step=x["step"], fields="hits misses", support=x["support"],
                                    before=x["hits"]+" "+x["misses"], after=y["hits"]+" "+y["misses"]))
    require(changes == read_table(root / "scale-changes.csv") and len(changes) == 200
            and len({r["run"] for r in changes}) == 30, "G11 strict failure")
    alpes = {}
    for r in read_table(out / "G10/alpes-alloc.csv"):
        name = r["batch"] + "/" + r["run"]
        steps = read_table(out / "G10" / name / "Saved/Reports/Tests/WorldData/steps.csv")[120:480]
        alpes[name] = sum(int(s["malloc"]) + int(s["realloc"]) for s in steps)
        require(len(steps) == 360 and alpes[name] == int(r["total"]) > 0, name)
    require(len(alpes) == 7, "Alpes allocation traces")
    return dict(archive_version=1, files=len(manifest), historical_over_68=18, both_over_700=7,
                pending_700=27, strict_mismatch_groups=30, strict_mismatch_steps=200, alpes_allocations=alpes)


def archive(out: Path, dev: Path, pkg: Path, ref: Path, rollback: Path):
    out.mkdir(parents=True)
    packages(out, dev, pkg, ref, rollback)
    collect(out, pkg / "RidgeRide/Maps")
    (out / "Archive.md").write_text(GUIDE, encoding="utf8")
    write_table(out / "manifest.csv", [dict(file=p.relative_to(out).as_posix(), bytes=p.stat().st_size,
                                             sha256=sha(p)) for p in sorted(out.rglob("*")) if p.is_file()])
    result = verify(out)
    (out / "history.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    return result


GUIDE = """# G13 历史对照

在工程根运行 `& $py -I -B Scripts/Validation/perf_archive.py $out` 只读重算本目录。退出 0 仅表示复现历史结果。对照 history.json，保留全部超限、待验及跨版严格失败。实跑按 ridge-performance 用新目录。开发包轮换后以 0027 复跑，禁用 current。packages.csv 记录原路径及清单摘要。0027 与 StepG1002 对 G11 交付清单逐文件相符，仅启动器有一行已知差异，副本另有测试说明。0025 用于固定与表示对照，0026 用于五档和回退。

原始目录在 Saved/Reports/Tests/WorldData 下。P7 取 P7/Run01/Followup01，固定夹具摘要取 P0/P7Baseline704。G11 取 G11/Run01，G10 取 G10/Run01/StepG1002。内部 command.txt 仅还原历史参数，临时安装目录已过期。Tools 保留 G13 冻结时的生成器和比较器，G11/Pairs/sources.csv 为当时工具摘要。启动采样后续增加后台 CPU 记录，历史缺测。按 manifest.csv 核对副本。

- G11/open.csv 对应 Pairs、Confirm 两批。O 为 0025，N 为 StepG1002。R 用 Inputs 下的正式 PB，A/B/C/D 为同源展开 JSON、展开 PB、共享定义 JSON、分块 PB，四种表示共用空场目录。种子 20261213。脚本生成物须与夹具摘要相符。计时只比相同输入和窗口。普通启动 0 单列，热启动 1 至 5 取中位数。1600 × 900 离屏，120 Hz，模拟 121 至 480 步，画面只取两端均在 120 至 480 步的 draw_ms 差，工作集在 300 至 500 步取非零中位数。消息合计含 read、parse、reference、convert、index。独立 RenderRide 的 paired.csv 与常规窗口分列。
- 玩法保持 states.csv 全字段 step,seat,index,x_cm,y_cm,z_cm,speed_cm_s,vz_cm_s,yaw_deg,grounded 和 events.txt、native 几何。五档 scale-states.csv 保持 step,seat,x,y,z,speed,vz,yaw,grounded,down,body。逐步按相同 QPC 精度比对，时钟参照 G10/Run01/StepG1001/Clock。旧录制 step,action,value 与 0014 仅按原导出精度比较。协议变化时从同一制作源生成新旧制品，先证实逐席与接触等价。缺证据时禁止跨格式推算或补填。
- 步计数 support,candidates,triangles,malloc,realloc,free,cache_hits,cache_misses 是实现观测。五档命中字段为 hits,misses，另有 parse,mesh。保留原严格比较器和失败，不因玩法一致而取消计数失败。五档保留原 Base、Candidate 的 105 组各一次，1 至 480 步严格比较非 us 字段，121 至 480 步预算。G11/scale-changes.csv 为原差异，16 席集中模拟不代表整场比赛。G10/AlpesFrames 为 30、60、144、不限帧路肩，逐步计数见 steps.csv，分帧见 frames.csv。
"""


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
