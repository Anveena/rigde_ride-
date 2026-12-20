"""G23 source guard for concrete loadout literals and selection-dependent gameplay.

This is a lexical check of handwritten production C++, not a data-flow proof.
The replay suite independently checks behavior when IDs, names and order vary.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Source/RidgeRide"
CATALOG = ROOT / "Assets/Loadouts/Catalog.json"

# Keep line numbers and string boundaries when ignoring comments and includes.
TOKENS = re.compile(r'^[ \t]*#\s*include\b[^\n]*|//[^\n]*|/\*.*?\*/|'
                    r'"(?P<string>(?:\\.|[^"\\])*)"|\'(?:\\.|[^\'\\])*\'', re.M | re.S)
NUMBER = r"(?:0x[\da-f]+|\d+)[ul]*\b"
COMPARE = r"(?:==|!=|<=|>=|<|>)"
SLOT = (r"\b(?:(?:Rider|Bike|Board|Skis|Vehicle|Equipment|Model|Loadout)Index|Rider|Bike|"
        r"CardSlot(?:\s*\(\s*\))?|(?:Choice|Selection|Loadout)\s*\.\s*Index\s*\(\s*\))(?!\w)")
IDENTITY = (r"\b(?:ModelId|RiderId|BikeId|VehicleId|EquipmentId|LoadoutId|ModelName|CurrentModel|"
            r"(?:Mesh|Resource|Asset|Model|Preview)Path|"
            r"(?:Selected)?(?:Rider|Bike|Snow|Equipment)Name|Get(?:ActiveEquipment|SelectedBike|SelectedRider)Name\s*\(\s*\)|"
            r"(?:Rider|Bike|Choice|Equipment|Item|Model|Vehicle)\s*(?:\.|->)\s*(?:Name|Mesh|Id|ModelId|PreviewPath))")
LITERAL = r'(?:TEXT\s*\(\s*|L)?"'
RULES = {
    "menu-index": rf"(?:{SLOT}\s*{COMPARE}\s*{NUMBER}|\b{NUMBER}\s*{COMPARE}\s*(?:[\w.\[\]>-]+\.)?{SLOT}|"
                  rf"\bswitch\s*\([^;{{}}]*?{SLOT}\s*\))",
    "menu-default": rf"\b(?:GetBikeChoice\s*\(|GetRidgeChoice\s*\(\s*(?:true|false)\s*,|"
                    rf"RidgeCatalog::At\s*\(\s*[^,;]+,)\s*{NUMBER}",
    "identity-test": rf"{IDENTITY}\s*(?:{COMPARE}\s*{LITERAL}|\.\s*(?:Contains|Equals|StartsWith|EndsWith)\s*\(\s*{LITERAL})",
    "id-parsing": r"\b(?:\w*Id|(?:Rider|Vehicle)\s*\[[^\]]+])\s*\.\s*"
                  r"(?:(?:StartsWith|EndsWith|Contains)\s*\(\s*(?:TEXT\s*\(\s*)?\"/?(?:bike|ski|snowboard|rider)|"
                  r"(?:Right|Mid|Left)\s*\(\s*\d+)",
    "model-path": r'"/Game/RidgeRide/(?:Characters|Vehicles)/(?:[a-z]+/)?[\w-]+/[\w.-]+',
}
PATTERNS = {key: re.compile(pattern, re.I) for key, pattern in RULES.items()}


def literals(catalog):
    values = {}
    for item in catalog["items"]:
        values[item["id"].casefold()] = "stable-id"
        values[item["display"]["name"].casefold()] = "display-name"
        for field in ("mesh", "atlas", "idle", "idle_accent"):
            if path := item["display"].get(field):
                values[path.casefold()] = "asset"
    for alias in catalog["redirects"]:
        values[alias["old_id"].casefold()] = "redirect"
    return values


def scan(text, values):
    findings = []

    def mask(token):
        string = token["string"]
        if string is not None:
            key = string.casefold()
            reason = values.get(key)
            if not reason and re.fullmatch(r"(?:rider|bike|snowboard|ski)\d+", key):
                reason = "legacy-id"
            if reason:
                findings.append((token.start(), reason))
            return token[0]
        return re.sub(r"[^\n]", " ", token[0])

    code = TOKENS.sub(mask, text)
    for reason, pattern in PATTERNS.items():
        findings.extend((m.start(), reason) for m in pattern.finditer(code))
    lines = text.splitlines()
    for offset, reason in sorted(findings):
        line = text.count("\n", 0, offset) + 1
        yield line, reason, lines[line - 1].strip()


def fixtures():
    # Two models of the same kind, then an unchanged ID with a renamed display.
    for name in ("Cobalt", "新展示名"):
        values = literals(dict(items=[dict(id=key, kind="Bike", display=dict(name=label))
                                      for key, label in [("CycleA", name), ("CycleB", "Aspen")]],
                               redirects=[dict(old_id="PriorCycle", target="CycleA")]))
        for reason, code in [
            ("stable-id", 'if (Id == TEXT("CycleA")) Power = 4;'),
            ("stable-id", 'return TEXT("CycleB") == Bike.Id;'),
            ("display-name", f'if (Title == TEXT("{name}")) Boost();'),
            ("redirect", 'if (Value == "PriorCycle") return;'),
            ("legacy-id", 'if (ID == TEXT("Rider11")) Boost();'),
            ("model-path", 'if (Path == TEXT("/Game/RidgeRide/Vehicles/Bikes/Old/Old.Old")) Boost();'),
            ("id-parsing", 'if (Id.StartsWith(TEXT("Snowboard"))) return;'),
            ("identity-test", 'if (Item.Name.Contains(TEXT("part"))) Boost();'),
            ("identity-test", 'if (CurrentModel.Contains(TEXT("/Bike"))) Show();'),
            ("identity-test", 'if (MeshPath.EndsWith(TEXT("SM_Sample"))) Boost();'),
            ("menu-index", 'const bool Extra = Selections[Seat].Rider /* old */\n == 1;'),
            ("menu-index", 'if (Choice.Index() == 3) Boost();'),
            ("menu-index", 'return 2 == Choice.Bike;'),
            ("menu-index", 'switch (Choice.BoardIndex) { case 1: Boost(); }'),
            ("menu-default", 'GetBikeChoice(1).Stats;'),
            ("", 'if (Rig == ERideRig::Bike || Item.Kind == ERidgeKind::Skis) Swap();'),
            ("", 'if (Kind == TEXT("Rider") && ValidId(Item.Id)) Register(Item);'),
            ("", 'auto B = RidgeCatalog::At(ERidgeKind::Bike, Choice.Bike);'),
            ("", 'if (Selection.Stage == ERidgeSelectionStage::Rider) SetIndex(Next);'),
            ("", 'if (Rider.bSpecial) Play(); // "CycleA"'),
            ("", 'if (Rider.Id == Other.Id) return;'),
        ]:
            detected = sorted({rule for _, rule, _ in scan(code, values)})
            passed = reason in detected if reason else not detected
            yield name, code, reason, ",".join(detected), passed


def write(path, fields, rows):
    with path.open("x", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("catalog", nargs="?", type=Path, default=CATALOG)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    tests = list(fixtures())
    write(args.out / "fixtures.csv", ["display", "source", "expected", "detected", "passed"], tests)

    values, inventory, issues = {}, [], []
    # Keep old labels covered when testing a renamed data update.
    for path in dict.fromkeys([CATALOG, args.catalog.resolve()]):
        raw = path.read_bytes()
        values.update(literals(json.loads(raw)))
        inventory.append((str(path), hashlib.sha256(raw).hexdigest(), "catalog"))
    for path in sorted(SOURCE.rglob("*")):
        rel = path.relative_to(SOURCE)
        if path.suffix not in {".h", ".cpp", ".inl", ".hpp"} or {"Tests", "Generated"}.intersection(rel.parts):
            continue
        raw = path.read_bytes()
        hits = list(scan(raw.decode("utf-8-sig"), values))
        inventory.append((rel.as_posix(), hashlib.sha256(raw).hexdigest(), len(hits)))
        issues.extend((rel.as_posix(), *hit) for hit in hits)
    write(args.out / "sources.csv", ["path", "sha256", "hits"], inventory)
    write(args.out / "findings.csv", ["path", "line", "rule", "source"], issues)
    failed = sum(not row[-1] for row in tests)
    count = sum(row[-1] != "catalog" for row in inventory)
    print(f"{count} files, {len(issues)} findings, {failed}/{len(tests)} failed fixtures")
    return int(not count or bool(issues) or bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
