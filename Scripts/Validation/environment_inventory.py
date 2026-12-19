"""Rebuild the shared art index and local search page from UE and production data."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Scripts/Build"))
from environment import CATALOG, read_catalog, read_json, require

OUT = ROOT / "Saved/Reports/Assets/Environment"
GAME = ROOT / "Content/RidgeRide/Environment"
STATUS = {"mesh": "已导入", "textures": "材质组", "reference": "仅参考", "source": "仅源件"}
TAGS = {"spring":"春", "summer":"夏", "autumn":"秋", "winter":"冬", "all":"不限",
        "temperate":"温带", "mountain":"山地", "arid":"干旱", "polar":"极地", "boreal":"寒温带",
        "tropical":"热带", "mixedForest":"混交林", "conifers":"针叶林", "meadow":"草甸",
        "scree":"碎石坡", "glacier":"冰川", "drainage":"冲积沟", "course":"赛事设施", "village":"村落"}
CONTACT = {"visual":"装饰", "tree":"树干", "tower":"塔柱", "building":"墙体", "lamp":"灯柱",
           "rail":"隔离栏", "fence":"围栏", "marker":"标杆", "outcrop":"岩壁",
           "trail-log":"倒木", "trail-root":"根盘", "trail-fin":"冰峰", "trail-ice":"裂冰",
           "trail-rock":"石障", "trail-tape":"赛带", "surface-only":"地表", "unverified":"未接入", "none":"无"}


def relative(file):
    return file.relative_to(ROOT).as_posix()


def check_render(log):
    # Cross-check proxies against the editor registry, including assets loaded by string.
    meshes = read_json(CATALOG / "MeshStats.json")
    text = log.read_text(encoding="utf-8-sig")
    rows = re.findall(r"Render mesh SM_(\w+) instances=(\d+) nanite=(\d) cooked=(\d)", text)
    seen = set()
    active = set()
    for code, count, proxy, cooked in rows:
        require(int(count) > 0 and code in meshes, f"Invalid batch {code}")
        require(int(proxy) == int(cooked) == meshes[code]["nanite"], f"Nanite mismatch {code}")
        seen.add(code)
        if proxy == "1":
            active.add(code)
    require(seen, "No environment meshes found")
    print(log.name, len(seen), "mesh IDs,", len(active), "Nanite IDs, absent", sorted(meshes.keys()-seen))


def index():
    assets, groups = read_catalog()
    ue = read_json(OUT / "registry.json")
    packages = {"/Game/"+p.relative_to(ROOT/"Content").with_suffix("").as_posix()
                for p in GAME.rglob("*.uasset")}
    require(packages == ue.keys(), "Re-export the live UE registry")
    for package, info in ue.items():
        require(info["kind"] != "ObjectRedirector", package)
        require(not any("/Maps/" in dep for dep in info["dependencies"]), package)
        if info["kind"] in ("Texture2D", "StaticMesh"):
            require(info.get("sourceAvailable") and (ROOT / info["importSource"]).is_file(),
                    f"Missing import source {package}")
    roots = {d for parent in ("Work", "Vegetation", "Buildings")
             for d in (CATALOG.parent/parent).iterdir() if d.is_dir()}
    require(roots == {CATALOG.parent/item["source"] for item in assets.values()}, "Unindexed source")
    sources = defaultdict(list)
    mesh_stats = {}
    rows = []
    for code, item in sorted(assets.items(), key=lambda pair: (pair[1]["category"], pair[0])):
        directory = CATALOG.parent / item["source"]
        files = sorted(p for p in directory.rglob("*") if p.is_file() and p.suffix != ".dvc")
        for p in files:
            if p.suffix.lower() in {".glb", ".blend", ".png", ".jpg"} and "Review" not in p.parts:
                sources[sha256(p.read_bytes()).hexdigest()].append(relative(p))
        preview = next((p for p in files if "Review" in p.parts and p.suffix == ".png" and
                        p.stem in ("Quarter", code, "Front")), None)
        owner = "/Game/RidgeRide/Environment/Field/"+code+"/"
        packages = {p: info for p, info in ue.items() if p.startswith(owner)}
        metric = ""
        if "mesh" in item:
            main = ue["/Game/RidgeRide/Environment/"+item["mesh"]]
            require(main["importSource"] == relative(directory/item["primary"]), code+" wrong primary")
            if "atlas" in item:
                atlas = directory/item["atlas"]
                require(atlas.read_bytes() in (directory/item["primary"]).read_bytes(), code+" atlas mismatch")
                require(any(meta.get("importSource") == relative(atlas) for meta in packages.values()),
                        code+" wrong atlas")
            mesh_stats[code] = {k: main[k] for k in ("sizeCm", "triangles", "slots", "nanite")}
            metric = "/".join(map(str, main["triangles"])) + (" · N" if main["nanite"] else "")
        memberships = [k for k, group in groups.items() if code in group["members"]]
        rows.append(dict(id=code, name=item["name"], category=item["category"], status=STATUS[item["status"]],
                         climate=[TAGS[k] for k in item["climates"]], season=[TAGS[k] for k in item["seasons"]],
                         habitat=[TAGS[k] for k in memberships], contact=CONTACT[item["contact"]],
                         source=relative(directory), package=owner if packages else "", metric=metric,
                         preview=relative(preview) if preview else "", stats=mesh_stats.get(code, {}),
                         files=[relative(p) for p in files], packages=sorted(packages)))
    duplicate = [g for g in sources.values() if len(g)>1]
    scripts = sorted(relative(p) for p in (ROOT/"Scripts/Assets/Environment").rglob("*.py"))
    libraries = sorted(relative(p) for p in (ROOT/"Scripts/Import").glob("import_alpes*.py"))
    audit = dict(items=rows, duplicate=duplicate, generators=scripts, importers=libraries,
                 packages=Counter(x["kind"] for x in ue.values()),
                 noRegistryRefs=[k for k,v in ue.items() if not v["referencers"]])
    print("Sources", len(rows), "UE", audit["packages"], "duplicate groups", duplicate)
    (OUT/"inventory.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2)+"\n",encoding="utf8")
    (CATALOG/"MeshStats.json").write_text(json.dumps(mesh_stats,indent=2,sort_keys=True)+"\n",encoding="utf8")
    return rows


def markdown(rows):
    lines = ["# 共享环境资产索引", "",
             "> 参考资料 · 生效 · 环境资产索引", "",
             "由 [environment_inventory.py](../../Scripts/Validation/environment_inventory.py) 生成。详见[复用规则](环境资产库.md)。点击编号查看制作目录。",
             "季节和气候表示当前造型建议使用的范围。接触列标识布置用途，实际碰撞取决于实例和接地数据。N 表示源网格开启 Nanite，三角数取自 UE 可读的各级网格，不能用它衡量 Nanite 实际绘制开销。", "",
             "| 编号 | 名称 | 分类 | 群落 | 气候 | 季节 | 接触 | 状态 | 各级三角数 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for item in rows:
        link = "[{}](../../{}/)".format(item["id"], item["source"])
        cells = [link,item["name"],item["category"]]+["、".join(item[k]) for k in ("habitat","climate","season")]
        cells += [item["contact"],item["status"],item["metric"] or "—"]
        lines.append("| "+" | ".join(cells)+" |")
    (ROOT/"Docs/Art/环境资产索引.md").write_text("\n".join(lines)+"\n",encoding="utf8")


def page(rows):
    template = (Path(__file__).with_name("environment.html")).read_text(encoding="utf8")
    public = [{k:v for k,v in r.items() if k not in ("files","packages")} for r in rows]
    (OUT/"index.html").write_text(template.replace("/* DATA */",json.dumps(public,ensure_ascii=False)
                                                    .replace("</","<\\/")),encoding="utf8")


if __name__ == "__main__":
    data = index()
    markdown(data)
    page(data)
    for filename in sys.argv[1:]:
        check_render(Path(filename))
