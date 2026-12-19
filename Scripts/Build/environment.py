"""Resolve reusable habitat roles into a temporary, editor-only placement plan."""
import json
from math import isfinite
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "Assets/Environment/Catalog"
SEASONS = {"spring", "summer", "autumn", "winter"}
CLIMATES = {"mountain", "polar", "temperate", "arid", "boreal", "tropical"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path):
    def unique(items):
        result = {}
        for key, value in items:
            require(key not in result, f"{path}: duplicate {key}")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)


def object_path(package):
    require(re.fullmatch(r"/Game/RidgeRide/(?:Environment|Maps)/[a-zA-Z0-9_/]+", package),
            f"Invalid environment package {package}")
    require((ROOT / "Content" / (package[6:] + ".uasset")).is_file(), f"Missing asset {package}")
    return package + "." + package.rsplit("/", 1)[-1]


def eligible(asset, climate, season):
    return all("all" in tags or value in tags for tags, value in
               ((asset["climates"], climate), (asset["seasons"], season)))


def read_catalog():
    assets = read_json(CATALOG / "Assets.json")
    communities = read_json(CATALOG / "Communities.json")["communities"]
    sources = set()
    meshes = set()
    for code, asset in assets.items():
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9]+", code), code)
        source = (CATALOG.parent / asset["source"]).resolve()
        require(source.is_relative_to(CATALOG.parent) and source.is_dir() and source not in sources, code)
        sources.add(source)
        for key, allowed in (("climates", CLIMATES), ("seasons", SEASONS)):
            require(asset[key] and set(asset[key]) <= allowed | {"all", "unknown"}, f"{code}: bad {key}")
        if asset["status"] == "mesh":
            require(asset["mesh"] not in meshes, f"{code}: duplicate mesh")
            meshes.add(asset["mesh"])
            object_path("/Game/RidgeRide/Environment/" + asset["mesh"])
    included = set()
    for name, group in communities.items():
        members = set(group["members"])
        require(members <= assets.keys() and set(group["roles"].values()) <= members, name)
        included.update(members)
    require(included == assets.keys(), "Assets without a community")
    return assets, communities


def validate_geometry(plan, count):
    route = plan["route"]
    expected = "village roadStart roadEnd rockStart rockEnd vergeStart alpineEnd groveStart understoryStart woodsStart treeStart copseStart copseEnd"
    require(set(route) == set(expected.split()), "Invalid placement route fields")
    indices = list(route.values())
    for key in ("crossings", "lifts", "timber", "flowers"):
        indices.extend(plan[key])
    require(all(type(i) is int and 0 <= i < count-1 for i in indices), "Route anchor out of bounds")
    for key in ("road", "rock", "copse"):
        require(0 < route[key+"Start"] <= route[key+"End"], key)
    x, y, step, towers = plan["liftCm"]
    require(all(isfinite(v) for v in (x, y, step)) and step > 0 and type(towers) is int
            and 0 <= towers <= 1024, "Invalid lift")
    for name, rows in plan["skylineMeters"].items():
        for row in rows:
            require(len(row) == 6 and all(map(isfinite, row)) and min(row[4:]) > 0, name)


def resolve(plan, count, library):
    assets, communities = read_catalog()
    recipe = read_json(CATALOG / "Layered.json")
    climate, season = plan["climate"], plan["season"]
    require(climate in CLIMATES and season in SEASONS, "Unknown climate or season")
    validate_geometry(plan, count)
    bindings = {}
    members = {}
    for group in plan["communities"]:
        require(group in communities, f"Missing community {group}")
        for role, code in communities[group]["roles"].items():
            require(role not in bindings, f"Duplicate role {role}")
            bindings[role] = code
            members[role] = communities[group]["members"]
    for role, code in plan.get("bindings", {}).items():
        require(role in bindings and code in members[role], f"Bad override {role}/{code}")
        base = assets[bindings[role]]
        require(base["category"] == assets[code]["category"] and base["contact"] == "visual",
                f"{role}: cannot swap contact geometry or category")
        bindings[role] = code
    materials = plan.get("materialOverrides", {})
    require(materials.keys() <= bindings.keys(), "Unbound material override")
    slots = {}
    for slot, row in recipe["slots"].items():
        role = row["role"]
        require(role in bindings, f"Missing role {role}")
        code = bindings[role]
        asset = assets[code]
        require(asset["status"] == "mesh" and asset["contact"] == row["contact"], f"Bad contact {code}")
        require(eligible(asset, climate, season), f"{role}: {code} unavailable for {climate} {season}")
        require(type(row["cullCm"]) is int and row["cullCm"] > 3500 and type(row["shadow"]) is bool, slot)
        slots[slot] = dict(id=code, model=object_path(library + "/" + asset["mesh"]),
                           material=object_path(materials[role]) if role in materials else "",
                           cullCm=row["cullCm"], shadow=row["shadow"])
    require(plan["skylineMeters"].keys() <= slots.keys(), "Unbound skyline")
    canopy = recipe["canopy"]
    require(len(canopy["broadleafChoice"]) == 2 and all(0 <= v <= 1 for v in
            [*canopy["broadleafChoice"], canopy["firShare"], canopy["birchShare"]]), "Invalid canopy mix")
    result = {k: plan[k] for k in ("route", "crossings", "lifts", "timber", "flowers", "liftCm", "skylineMeters")}
    return dict(result, slots=slots, terrainMaterial=object_path(plan["terrainMaterial"]), canopy=canopy)
