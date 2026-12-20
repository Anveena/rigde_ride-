"""G24 read-only batch audit against authoring IDs, exports and G23 proxy mappings."""
import argparse
import csv
from hashlib import file_digest
import json
from pathlib import Path


PLAN = Path("Docs/Art/Standards/G24分批交接.md")
MAPPING = Path("Docs/Engineering/Architecture/人车板目录与兼容性.md")
CATALOG = Path("Assets/Loadouts/Catalog.json")
FIELDS = ("contact", "motion", "anchors", "actions")
GROUPS = {"Rider": ("Characters", "R", "人"), "Bike": ("Vehicles/Bikes", "B", "车"),
          "Board": ("Vehicles/Snowboards", "N", "单板"), "Skis": ("Vehicles/Skis", "S", "双板")}
SINGLES = {"R0": ("Rider11", "G23 G24"), "B0": ("Bike01", "R0"), "N0": ("Snowboard01", "R0"),
           "S0": ("Ski02", "R0"), "R1": ("Rider01", "R0 B0 N0 S0"),
           "X1": ("Rider02", "补主导出"), "X2": ("Bike14", "补整车")}


def rows(path):
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("| ") and line.endswith(" |"):
            yield [cell.strip() for cell in line[1:-1].split("|")]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def batches(table, stock):
    seen, owners = {"G23", "G24", "补主导出", "补整车"}, {}
    for batch, assets, deps, suite, focus in table:
        check(batch and batch not in seen, f"{batch}: duplicate batch")
        ids = assets.split()
        check(1 <= len(ids) <= 3, f"{batch}: size {len(ids)}")
        check(bool(focus), f"{batch}: missing regression detail")
        for key in ids:
            check(key not in owners, f"{batch}: repeated {key}")
            check(key in stock, f"{batch}: unknown {key}")
            _, prefix, expected = GROUPS[stock[key][0]]
            if batch in SINGLES:
                target, requires = SINGLES[batch]
                check(assets == target, f"{batch}: expected only {target}")
            else:
                requires = prefix + "0 R1"
            if batch.startswith("X"):
                expected = {"X1": "暂缓", "X2": "展示"}.get(batch)
            else:
                check(batch.startswith(prefix), f"{batch}: wrong category {key}")
            check(suite == expected, f"{batch}: expected regression {expected}")
            check(deps == requires and seen.issuperset(deps.split()), f"{batch}: prerequisites {deps}")
            owners[key] = batch
        seen.add(batch)
    check(seen.issuperset(SINGLES), f"missing samples or holds {sorted(SINGLES.keys() - seen)}")
    check(stock.keys() == owners.keys(), f"missing IDs {sorted(stock.keys() - owners.keys())}")
    return owners


def definitions(items, stock, mapping):
    result = {}
    for item in items:
        key = item["id"]
        check(key in stock and key != "Rider02", f"{key}: unexpected G23 definition")
        check(key not in result, f"{key}: duplicate G23 definition")
        kind = stock[key][0]
        check(item.get("kind") == kind, f"{key}: expected {kind}")
        frame = key == "Bike14"
        check(item.get("display_only") is frame, f"{key}: display_only expected {frame}")
        if frame:
            check(item.get("is_default") is False, f"{key}: frame cannot be default")
        for field, expected in zip(FIELDS, mapping[kind], strict=True):
            value = "" if frame else expected
            check(item.get(field, "") == value, f"{key}: {field} expected {value!r}, got {item.get(field)!r}")
        result[key] = item
    missing = stock.keys() - result.keys() - {"Rider02"}
    check(not missing, f"missing G23 definitions {sorted(missing)}")
    return result


def write(path, header, records):
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(records)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    out.mkdir(parents=True)
    stock = {}
    for kind, (folder, _, _) in GROUPS.items():
        for model in sorted((Path("Assets") / folder).iterdir()):
            if model.is_dir():
                key = model.name
                check(key not in stock, f"duplicate directory {key}")
                stock[key] = kind, model / "Export" / (key + ".glb")

    catalog = json.loads(CATALOG.read_bytes())
    check(catalog["protocol"] == catalog["rules"] == 1, "review G23 version")
    mappings = [(kind, fields) for kind, *fields in rows(MAPPING) if kind in GROUPS]
    mapping = dict(mappings)
    check(len(mappings) == len(GROUPS) and mapping.keys() == GROUPS.keys(), "invalid G23 mapping table")
    table = [row for row in rows(PLAN) if row[0] not in ("批次", "---")]
    owners = batches(table, stock)
    items = definitions(catalog["items"], stock, mapping)
    exports = []
    inventory = []
    for key, (kind, path) in stock.items():
        check(path.is_file() == (key != "Rider02"), f"{key}: review main export {path}")
        item = items.get(key, {})
        status = {"Rider02": "no main export", "Bike14": "display only"}.get(key, "proxy only")
        inventory.append((owners[key], key, kind, status, path.as_posix(), path.is_file(),
                          *(item.get(f, "") for f in FIELDS), item.get("display", {}).get("mesh", "")))
        exports.extend(sorted(path.parent.glob("*.glb")))
    write(out / "inventory.csv", ("batch", "id", "kind", "status", "main", "exists", *FIELDS, "displayMesh"),
          inventory)
    write(out / "sources.csv", ("path", "bytes", "sha256"),
          ((p.as_posix(), p.stat().st_size, digest(p)) for p in [PLAN, MAPPING, CATALOG, *exports]))

    cases = []

    def probe(label, expected, function, *args):
        observed = ""
        try:
            function(*args)
        except ValueError as error:
            observed = str(error)
        cases.append((label, expected, observed, observed.startswith(expected) if expected else not observed))

    def edit(batch, column, value):
        copy = [row[:] for row in table]
        next(row for row in copy if row[0] == batch)[column] = value
        return copy

    probe("inventory", "", batches, table, stock)
    probe("reverse catalog", "", definitions, reversed(catalog["items"]), stock, mapping)
    probe("capacity", "B01: size", batches, edit("B01", 1, "Bike02 Bike03 Bike04 Bike05"), stock)
    probe("duplicate", "B01: repeated Bike01", batches, edit("B01", 1, "Bike01"), stock)
    probe("omitted", "missing IDs", batches, [r for r in table if r[0] != "N01"], stock)
    probe("dependency", "R1: prerequisites", batches, edit("R1", 2, "R0"), stock)
    probe("wrong suite", "S0: expected regression", batches, edit("S0", 3, "单板"), stock)
    for key, field, value in (("Bike14", "display_only", False), ("Bike14", "anchors", "BikeProxy"),
                              ("Ski02", "anchors", "BoardProxy"), ("Rider01", "actions", "")):
        changed = dict(items)
        changed[key] = {**items[key], field: value}
        probe(f"{key}/{field}", f"{key}: {field}", definitions, changed.values(), stock, mapping)
    write(out / "fixtures.csv", ("case", "expectedPrefix", "diagnostic", "passed"), cases)
    print(f"{len(table)} batches, {len(stock)} directories, {len(exports)} GLBs, {len(items)} definitions")
    return int(not all(record[-1] for record in cases))


if __name__ == "__main__":
    raise SystemExit(main())
