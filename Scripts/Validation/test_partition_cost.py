"""Check partition resource diagnostics through the actual compiler before writing any pages."""
from collections import defaultdict
from copy import deepcopy
from csv import DictReader
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from partition_fixture import source
from test_world_baseline import require, write_table
from world_partition import compile_partition


def read(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(DictReader(stream))


def zone(row):
    return int(row["x"]), int(row["y"])


def inspect(src, folder):
    inventory = {a.id: a for a in src.assets}
    users = defaultdict(set)
    costs = defaultdict(dict)
    refs = read(folder/"dependencies.csv")
    for row in refs:
        xy, key = zone(row), row["asset"]
        require(key not in costs[xy], f"Double charge {xy} {key}")
        users[key].add(xy)
        asset = inventory[key]
        require(row["kind"] == asset.kind and int(row["size_bytes"]) == asset.size_bytes and
                row["hard"] == "|".join(sorted(asset.hard)), f"Dependency {xy} {key}")
        costs[xy][key] = asset.size_bytes
    for row in refs:
        require((int(row["owner_x"]), int(row["owner_y"])) == min(users[row["asset"]]), "Shared owner")
    require(set(users) == set(inventory) and len(users["SharedContact"]) > 1, "Incomplete inventory")
    require(any(r["path"] == "Summit -> SummitMesh -> SummitMat -> SummitTex" for r in refs), "Hard path")
    require("GroundTex" in costs[0, 0] and "SummitTex" not in costs[0, 0], "Local closure")

    regions = read(folder/"regions.csv")
    require(len({zone(r) for r in regions}) == len(regions), "Duplicate region")
    require(sum(int(r["owned_asset_bytes"]) for r in regions) == sum(a.size_bytes for a in src.assets),
            "World asset size")
    require(sum("LongRoad=1" in r["shapes"] for r in regions) == 66, "Road coverage")
    for row in regions:
        xy = zone(row)
        for kind in ("mesh", "texture", "material", "contact"):
            require(sum(n for k, n in costs[xy].items() if inventory[k].kind == kind) == int(row[kind+"_bytes"]),
                    f"Kind charge {xy} {kind}")
        require(int(row["total_bytes"]) == sum(costs[xy].values()) + int(row["geometry_bytes"]), f"Budget {xy}")
        if "LongRoad=1" in row["shapes"]:
            require(int(row["contact_triangles"]) >= 4096, "Contact underestimated")
    return max(int(row["total_bytes"]) for row in regions)


def run(report):
    src = source()
    base = report/"Sample"
    base.mkdir(parents=True)
    compile_partition(src, base, report=base)
    peak = inspect(src, base)
    exact = report/"Exact"
    exact.mkdir()
    compile_partition(src, exact, budget_bytes=peak)
    for file in base.glob("*.pb"):
        require(file.read_bytes() == (exact/file.name).read_bytes(), f"Changed content {file.name}")

    results = []
    for case, diagnostic in (("Budget", "Zone budget exceeded"), ("Remote", "Remote asset"),
                             ("Missing", "Missing hard reference"), ("Cycle", "Hard reference cycle"),
                             ("Duplicate", "Duplicate asset ID"), ("BadSize", "Invalid asset cost"),
                             ("BadRegion", "Invalid asset region")):
        changed = deepcopy(src)
        assets = {a.id: a for a in changed.assets}
        if case == "Remote":
            assets["GroundTex"].hard.append("SummitTex")
        elif case == "Missing":
            assets["GroundMesh"].hard.append("MissingMaterial")
        elif case == "Cycle":
            assets["GroundTex"].hard.append("GroundMesh")
        elif case == "Duplicate":
            changed.assets.append(assets["GroundMat"])
        elif case == "BadSize":
            assets["GroundMesh"].size_bytes = 0
        elif case == "BadRegion":
            assets["SummitMesh"].region.lo[1] = float("nan")
        budget = peak - 1 if case == "Budget" else 1 << 30
        dest = report/case
        dest.mkdir()
        try:
            compile_partition(changed, dest, budget_bytes=budget)
        except ValueError as error:
            message = str(error)
            require(diagnostic in message and not list(dest.iterdir()), f"Wrong rejection {case} {message}")
            if case in ("Budget", "Remote"):
                require("zone=(" in message and "path=" in message and "bytes=" in message, message)
            if case == "Remote":
                require("GroundMat -> GroundTex -> SummitTex" in message, message)
            results.append(dict(case=case, budget=budget, error=message))
            write_table(report/"rejected.csv", results)
        else:
            raise AssertionError(f"Accepted {case}")
    print("PASS partition costs", peak, "bytes peak", len(results), "rejections")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
