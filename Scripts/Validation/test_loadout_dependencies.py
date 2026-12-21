"""G25. Inspect the shipped IoStore imports and publish a larger data-only loadout inventory."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_loadout_update import CURRENT, EXPERIMENTS, verify_versions
from environment import ROOT, read_json, require
import data_update as data
import loadouts


def run(out, label, cmd):
    with (out/(label+".log")).open("xb") as log:
        log.write((subprocess.list2cmdline(cmd)+"\n").encode())
        log.flush()
        subprocess.run(cmd, cwd=ROOT, timeout=240, creationflags=subprocess.CREATE_NO_WINDOW,
                       stdout=log, stderr=subprocess.STDOUT, check=True)


def enlarge(source):
    # Keep Board unchanged. The split route wraps backwards to the final board.
    rows = source["items"]
    kinds = ("Bike", "Rider", "Skis")
    stock = {k: [r for r in rows if r["kind"] == k and not r["display_only"]] for k in kinds}
    added = []
    for i in range(4096-len(rows)):
        kind = kinds[i % len(kinds)]
        item = deepcopy(stock[kind][(i//len(kinds)) % len(stock[kind])])
        key = f"Extra{kind}{i:04d}"
        item.update(id=key, shipping=False, is_default=False)
        item["display"]["name"] = key
        rows.append(item)
        added.append(key)
    return sorted(added)


def expand(pkg, out, version, info, before):
    require(version and re.fullmatch("[a-zA-Z0-9_-]+", version), "new experiment name required")
    original = (pkg/data.LOADOUTS).read_bytes()
    require(original == loadouts.compile_catalog(ROOT), "base catalog mismatch")
    pointer = CURRENT.read_bytes()
    trial = ROOT/"Saved/Temp/Tests"/("LoadoutStock-"+version)
    source = read_json(ROOT/loadouts.SOURCE)
    added = enlarge(source)
    path = trial/loadouts.SOURCE
    path.parent.mkdir(parents=True)
    data.write_json(path, source)
    run(out, "publish", ["pwsh", "-NoProfile", "-File", "Scripts/Build/Build-Win64.ps1",
        "-DataOnly", "-Loadouts", "-BasePackage", str(pkg), "-Workspace", str(trial), "-Version", version])
    dest = EXPERIMENTS/version
    check = base.check_build(dest, out, "expanded")
    require(CURRENT.read_bytes() == pointer and base.check_build(pkg, out, "after") == info, "base changed")
    require(check["BaseVersion"] == info["Version"] and set(info["Files"]) == set(check["Files"]) and
            [k for k in info["Files"] if info["Files"][k] != check["Files"][k]] == [data.LOADOUTS],
            "program, maps or Cook changed")
    expanded = (dest/data.LOADOUTS).read_bytes()
    after = verify_versions(check, expanded)
    require(expanded == loadouts.compile_catalog(trial) and check["Changes"] == loadouts.diff(original, expanded)
            and check["Changes"]["added"] == added and len(after["items"]) == 4096 and
            after["items"][:len(before["items"])] == before["items"] and after["resources"] == before["resources"],
            "changed choices, capabilities or dependencies")
    return dict(base=info["Version"], version=version, before=len(before["items"]), after=len(after["items"]),
                added=len(added), uniqueRoots=len(after["resources"]), kinds=Counter(x["kind"] for x in after["items"]),
                originalBytes=len(original), expandedBytes=len(expanded), path=str(dest), source=str(path))


def export(pkg, out, info):
    tool = str(Path(os.environ["UE_59_ROOT"])/"Engine/Binaries/Win64/UnrealPak.exe")
    paks = pkg/"RidgeRide/Content/Paks"
    containers = {pkg/k for k in info["Files"] if k.endswith(".utoc")}
    require(containers == set(paks.glob("*.utoc")), "extraneous container")
    run(out, "describe", [tool, "IoStore", "-Describe="+str(paks/"global.utoc"),
                          "-DumpToFile="+str(out/"imports.txt")])
    run(out, "list", [tool, "-ListContainer="+str(paks/"*.utoc"), "-Csv="+str(out/"chunks.csv")])


def closure(graph, root, roots):
    seen = set()
    stack = [root]
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        require(name in graph, f"missing Cook dependency {root} -> {name}")
        require(name == root or name not in roots, f"unexpected hard reference {root} -> {name}")
        seen.add(name)
        stack.extend(graph[name])
    return sorted(seen)


def check_roots(graph, roots):
    groups = {key: closure(graph, key, roots) for key in sorted(roots)}
    for owner, refs in graph.items():
        incoming = (refs & roots) - {owner}
        require(not incoming, f"external hard reference {owner} -> {sorted(incoming)}")
    return groups


def controls(graph, roots):
    root, other = sorted(roots)[:2]
    tests = {
        "unselected": ({root: {other}}, "unexpected hard reference"),
        "indirect": ({root: {"testMaterial"}, "testMaterial": {other}}, "unexpected hard reference"),
        "world": ({"testMap": {other}}, "external hard reference"),
        "missing": ({root: {"missingAsset"}}, "missing Cook dependency")
    }
    errors = {}
    for label, (patch, expected) in tests.items():
        try:
            check_roots(graph | patch, roots)
        except ValueError as exc:
            require(expected in str(exc), f"{label}: {exc}")
            errors[label] = str(exc)
        else:
            raise ValueError("accepted "+label)
    return errors


def packages(out):
    # Use the exact installed container, not a mutable editor registry. UnrealPak
    # -Describe emits resolved object imports. Join bulk chunks by PackageId.
    by_id = defaultdict(list)
    for row in base.read_table(out/"chunks.csv"):
        row = {key.strip(): value.strip() for key, value in row.items()}
        if row["ChunkType"] in ("ExportBundleData", "BulkData", "OptionalBulkData", "MemoryMappedBulkData"):
            by_id[row["PackageId"]].append(row)
    text = (out/"imports.txt").read_text(encoding="utf-8-sig")
    pieces = re.split(r"^Package '(.+)' Summary$", text, flags=re.M)
    graph, details = {}, {}
    for name, block in zip(pieces[1::2], pieces[2::2], strict=True):
        key = re.search(r"PackageId: (0x\w+)", block)[1]
        rows = by_id.pop(key)
        require(name not in graph and sum(r["ChunkType"] == "ExportBundleData" for r in rows) == 1,
                "missing or multiple package chunks "+name)
        imports = re.findall(r"\tImport \d+: '(.*)'\s+GlobalImportIndex: (\S+)", block)
        require(len(imports) == int(re.search(r"ImportCount: (\d+)", block)[1]) and
                all(p.startswith("/") if index != "<null>" else not p for p, index in imports), "unresolved import "+name)
        refs = {p.partition(".")[0] for p, _ in imports if p and not p.startswith("/Script/")}
        graph[name] = refs
        classes = dict(re.findall(r"\tExport \d+: '(.+)'\s+OuterIndex: <null>\s+ClassIndex: \w+ '(.+)'", block))
        kind = classes.get(name.rsplit("/", 1)[1], "").rsplit("/", 1)[-1]
        details[name] = dict(packageId=key, assetClass=kind, imports=sorted(refs),
                             storedBytes=sum(int(r["CompressedSize"]) for r in rows),
                             cookBytes=sum(int(r["Size"]) for r in rows))
    require(graph and not by_id, "unmatched chunks")
    return graph, details



def audit(out, info, inventory, pkg):
    graph, details = packages(out)
    roots = {path.partition(".")[0] for path in inventory["resources"]}
    groups = check_roots(graph, roots)
    reached = sorted(set().union(*groups.values()))
    contract = data.DataContract.FromString((pkg/data.CONTRACT).read_bytes())
    data.check_assets(contract, [p for p in reached if p.startswith("/Game/")])
    require(all(details[p]["assetClass"] for p in reached), "unclassified dependency")
    for p in reached:
        if details[p]["assetClass"] in ("SkeletalMesh", "StaticMesh", "AnimSequence"):
            require(p in roots, "undeclared mesh or animation "+p)
    data.write_json(out/"packages.json", {p: details[p] for p in reached}, True)
    data.write_json(out/"closures.json", groups, True)
    negative = controls(graph, roots)
    negative.update(trace_controls({item["id"]: item for item in inventory["items"]}, groups, details))
    data.write_json(out/"controls.json", negative, True)

    expected = dict(cards="Texture2D", floor="Material", wall="Material", idle="AnimSequence",
                    idle_accent="AnimSequence", atlas="Texture2D")
    costs, combos = [], Counter()
    for item in inventory["items"]:
        expected["mesh"] = "SkeletalMesh" if item["kind"] == "Rider" else "StaticMesh"
        if item["proxy"]:
            combos[item["kind"]] += 1
        for role, resource in item["resources"].items():
            key = resource.partition(".")[0]
            require(details[key]["assetClass"] == expected[role], f"{resource}: expected {expected[role]}")
            deps = groups[key]
            costs.append(dict(id=item["id"], kind=item["kind"], proxy=item["proxy"], formal=item["formal"],
                              role=role, path=resource, packages=len(deps),
                              storedBytes=sum(details[k]["storedBytes"] for k in deps),
                              cookBytes=sum(details[k]["cookBytes"] for k in deps)))
    base.write_table(out/"roots.csv", costs)
    data.write_json(out/"selection.json", dict(version=info["Version"], versions=info["Versions"],
                    redirects=inventory["redirects"], items=inventory["items"]), True)
    return dict(version=info["Version"], definitions=len(inventory["items"]), direct=len(roots),
                containerPackages=len(graph), closure=len(reached), byClass=Counter(details[k]["assetClass"] for k in reached),
                controls=len(negative), proxy=combos, formal=sum(row["formal"] for row in inventory["items"]),
                proxyCombinations=combos["Rider"]*combos["Bike"]*(combos["Board"]+combos["Skis"]))


def needs(selection, items):
    ids = selection["id"].split("/")
    models = [items[k]["resources"] for k in ids]
    if selection["room"] == "0":
        if len(ids) == 1:
            return {models[0]["atlas"]}
        return {obj["mesh"] for obj in models}
    paths = {models[0]["floor"], models[0]["wall"], models[0]["mesh"]}
    if selection["cards"] == "1":
        paths.add(models[0]["cards"])
    if len(ids) == 1:
        paths.update([models[0]["idle"], models[0]["idle_accent"]])
    else:
        paths.update([items[selection["bike"]]["resources"]["mesh"], models[1]["mesh"]])
    if "atlas" in models[-1]:
        paths.add(models[-1]["atlas"])
    return paths


def trace(log, items, groups, details, route, events):
    # Only positive routes here. Deliberate budget denials and synthetic assets
    # belong to the fault tests, never to a normal measurement.
    tickets, selected, pending, live = {}, {}, set(), {}
    visible = {}
    released, issued = set(), set()
    reads = closes = loads = peak = peak_bytes = 0
    epoch = None
    for number, line in enumerate(log.splitlines(), 1):
        match = re.search(r"\bGear(Budget|Select|Drop|Preview|Request|Loaded|Failed|Release|Close) world=", line)
        if not match:
            continue
        event = match[1]
        entry = dict(re.findall(r"(\w+)=(\S+)", line[match.start():]))
        seat, path = entry.get("seat"), entry.get("path")
        location = f"{route}:{number} {event}"
        if event == "Budget":
            require(epoch is None, "overlapping pool "+location)
            epoch = entry["world"]
            budget = (entry["cpu"], entry["gpu"])
            start = reads
        require(epoch == entry["world"], "stale world "+location)
        if event == "Select":
            require(entry["denied"] == "0", "budget denied "+location)
            tickets[seat] = entry["gen"]
            selected[seat] = needs(entry, items)
            visible[seat] = selected[seat].copy()
            ids = entry["id"].split("/")
            if entry["room"] == "1" and len(ids) == 2 and items[ids[1]]["kind"] in ("Board", "Skis"):
                reserve = items[entry["bike"]]["resources"]["mesh"]
                if reserve != items[ids[1]]["resources"]["mesh"]:
                    visible[seat].discard(reserve)
        elif event == "Drop":
            require(tickets.pop(seat) == entry["gen"], "stale drop "+location)
            del selected[seat], visible[seat]
        elif event == "Preview":
            require(entry["ready"] == "1" and tickets[seat] == entry["gen"] and
                    visible[seat] <= live.keys(), "stale or incomplete preview "+location)
        elif event == "Request":
            users = sum(path in s for s in selected.values())
            require(users == int(entry["users"]) > 0 and entry["issued"] == "1" and
                    path not in pending and path not in live, "duplicate or unselected "+location)
            reads += 1
            pending.add(path)
            issued.add(path)
        elif event == "Loaded":
            require(path in pending, "unexpected completion "+location)
            pending.remove(path)
            live[path] = int(entry["bytes"])
            loads += 1
        elif event == "Release":
            pending.discard(path)
            live.pop(path, None)
            released.add(path)
        elif event == "Close":
            require(not pending and not live and int(entry["reads"]) == reads-start and entry["roots"] == "0" and
                    (entry["cpu"], entry["gpu"]) == budget, "incomplete release "+location)
            closes += 1
            epoch = None
            tickets.clear()
            selected.clear()
            visible.clear()
            released.clear()
        elif event == "Failed":
            raise ValueError("failed dependency "+location)
        if event in ("Select", "Drop"):
            wanted = set().union(*selected.values())
            require(not (wanted & released) and pending | live.keys() <= wanted, "premature release or leak "+location)
            if event == "Select":
                require(int(entry["roots"]) == len(wanted), "dependency count "+location)
            released.clear()
        size = sum(live.values())
        peak = max(peak, len(live))
        peak_bytes = max(peak_bytes, size)
        events.append(dict(route=route, line=number, world=entry["world"], event=event, seat=seat,
                           generation=entry.get("gen"), selection=entry.get("id"), path=path,
                           pending=len(pending), loaded=len(live), exclusiveBytes=size))
    require(reads >= loads > 0 and len(issued) < len(groups), "empty or whole inventory "+route)
    packages_used = set().union(*(groups[p.partition(".")[0]] for p in issued))
    return dict(route=route, requests=reads, roots=len(issued), completions=loads, peakLoaded=peak,
                peakExclusiveBytes=peak_bytes, packages=len(packages_used), closes=closes,
                cookBytes=sum(details[k]["cookBytes"] for k in packages_used),
                storedBytes=sum(details[k]["storedBytes"] for k in packages_used),
                endPending=len(pending), endLoaded=len(live), paths="|".join(sorted(issued)))


def trace_controls(items, groups, details):
    bike = next(item for item in items.values() if item["kind"] == "Bike" and "atlas" in item["resources"])
    path = bike["resources"]["atlas"]
    select = f"GearSelect world=1 seat=1 gen=1 id={bike['id']} denied=0 roots=1 room=0"
    request = f"GearRequest world=1 users=1 issued=1 path={path}"
    loaded = f"GearLoaded world=1 bytes=1 path={path}"
    release = f"GearRelease world=1 path={path}"
    sample = ["GearBudget world=1 cpu=2 gpu=2", select, request, loaded]
    trace("\n".join(sample), items, groups, details, "valid", [])
    rejected = {}
    for name, extra, error in [
        ("duplicate", [request], "duplicate or unselected"),
        ("stale", ["GearPreview world=1 seat=1 gen=2 ready=1"], "stale or incomplete"),
        ("wrong-world", [loaded.replace("world=1", "world=2")], "stale world"),
        ("early-release", [release, select.replace("seat=1 gen=1", "seat=2 gen=2")], "premature release"),
        ("residual", ["GearClose world=1 roots=0 reads=1 cpu=2 gpu=2"], "incomplete release"),
    ]:
        try:
            trace("\n".join(sample + extra), items, groups, details, name, [])
        except ValueError as exc:
            require(error in str(exc), f"{name}: {exc}")
            rejected[name] = str(exc)
        else:
            raise ValueError("accepted "+name)
    return rejected


def check_logs(raw, out, info, inventory):
    from test_loadout_resources import runs
    plan = read_json(raw/"plan.json")
    require(info == read_json(raw/"Base-BuildInfo.json"), "measurement base package mismatch")
    if plan["mode"] != "baseline":
        extra = read_json(raw/"Expanded-BuildInfo.json")
        require(extra["BaseVersion"] == info["Version"] and set(extra["Files"]) == set(info["Files"]) and
                [k for k in info["Files"] if extra["Files"][k] != info["Files"][k]] == [data.LOADOUTS],
                "measurement Cook mismatch")
    items = {row["id"]: row for row in inventory["items"]}
    groups, details = read_json(out/"closures.json"), read_json(out/"packages.json")
    events, summary, errors = [], [], []
    for case, _, _, _, folder in runs(plan["cases"], plan["mode"]):
        path = raw/folder/("swap" if case == "Swap" else "")/"game.log"
        try:
            row = trace(path.read_text(encoding="utf-8-sig"), items, groups, details,
                        folder.as_posix(), events)
            # The timed swap process tears down its viewport. The two menu
            # tests stop via automation while the selected ride is still live.
            require(not row["endPending"], "pending requests at exit "+folder.as_posix())
            if case == "Swap":
                require(row["requests"] == row["completions"] == row["peakLoaded"] == 5 and
                        row["closes"] == 1 and not row["endLoaded"], "incomplete ride or shutdown "+folder.as_posix())
            else:
                require(row["endLoaded"] == (3 if case == "Solo" else 6),
                        "selected ride dependencies incomplete "+folder.as_posix())
            summary.append(row)
        except (ValueError, KeyError, OSError) as exc:
            errors.append(dict(log=str(path), error=str(exc)))
    for case in plan["cases"]:
        matched = [row for row in summary if row["route"].startswith(case+"/")]
        if len({row["paths"] for row in matched}) != 1:
            errors.append(dict(case=case, error="different root sets for same local selection"))
    if events:
        base.write_table(out/"events.csv", events)
    if summary:
        base.write_table(out/"usage.csv", summary)
    data.write_json(out/"errors.json", errors, True)
    require(summary and not errors, "usage discrepancies, see errors.json")
    return len(summary)


def check_travel(raw, out, info, inventory):
    from test_world_travel import evidence
    require(info == read_json(raw/"before-BuildInfo.json") == read_json(raw/"after-BuildInfo.json"),
            "travel build mismatch")
    items = {row["id"]: row for row in inventory["items"]}
    groups, details = read_json(out/"closures.json"), read_json(out/"packages.json")
    events, checks, curve = [], [], []
    for case in ("CycleSingle", "CycleSplit"):
        log, visits = evidence(raw, case)
        summary = trace(log, items, groups, details, case, events)
        require(summary["closes"] >= len(visits) and summary["endLoaded"] == 1 and
                not summary["endPending"], case+" did not return to cover")
        # Sample component/object counts and process residency at identical
        # visit boundaries. Retain in-flight reads separately from held roots.
        snapshot = {}
        for event in events:
            if event["route"] == case:
                snapshot[event["line"]] = event
        latest = None
        rows = []
        for number, line in enumerate(log.splitlines(), 1):
            latest = snapshot.get(number, latest)
            if "TravelVisit " not in line:
                continue
            visit = visits[len(rows)]
            require(latest and latest["world"] == visit["world"], case+" stale world")
            require(visit["visit"] != "menu" or (latest["loaded"] == 1 and latest["pending"] == 0),
                    case+" residual menu roots")
            rows.append(dict(route=case, **visit, roots=latest["loaded"], pending=latest["pending"],
                             exclusiveBytes=latest["exclusiveBytes"]))
        require(len(rows) == len(visits) == 202, case+" visits")
        checks.append(summary)
        curve.extend(rows)
    base.write_table(out/"travel-events.csv", events)
    base.write_table(out/"travel-usage.csv", checks)
    base.write_table(out/"travel-curve.csv", curve)
    return len(curve)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "expand"))
    parser.add_argument("package", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("version", nargs="?")
    parser.add_argument("--logs", type=Path, help="test_loadout_resources raw run directory")
    parser.add_argument("--travel", type=Path, help="test_world_travel raw run directory")
    args = parser.parse_args()
    pkg, out = args.package.resolve(strict=True), args.out.resolve()
    require(out.is_relative_to(ROOT/"Saved/Reports"), "new report path required")
    out.mkdir(parents=True)
    info = base.check_build(pkg, out, "base")
    inventory = verify_versions(info, (pkg/data.LOADOUTS).read_bytes())
    if args.mode == "expand":
        require(not args.logs and not args.travel, "use audit to check logs")
        result = expand(pkg, out, args.version, info, inventory)
    else:
        require(not args.version, "unexpected version")
        export(pkg, out, info)
        result = audit(out, info, inventory, pkg)
        if args.logs:
            result["logs"] = check_logs(args.logs.resolve(strict=True), out, info, inventory)
        if args.travel:
            result["visits"] = check_travel(args.travel.resolve(strict=True), out, info, inventory)
    data.write_json(out/"result.json", result, True)
    print("PASS", result)


if __name__ == "__main__":
    main()

