"""Compile the shared proxy loadout catalog. Never infer gameplay from display metadata."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import generate

generate.python_runtime()
sys.path.insert(0, str(generate.GENERATED))
from Loadout import catalog_pb2 as pb

SOURCE = "Assets/Loadouts/Catalog.json"
# v1 has one contact and motion strategy per category.
STRATEGIES = {"Rider": ("Body", "Rider"), "Bike": ("Wheels", "Cycle"),
              "Board": ("SingleEdge", "Board"), "Skis": ("TwinEdges", "Skis")}
FOLDERS = {"Rider": "Characters", "Bike": "Vehicles/Bikes",
           "Board": "Vehicles/Snowboards", "Skis": "Vehicles/Skis"}
SHARED = {role: f"/Game/RidgeRide/UI/Selection/Turntables/{name}.{name}" for role, name in
          (("cards", "T_LoadoutCards"), ("floor", "M_ShowroomSlate"), ("wall", "M_ShowroomWall"))}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def version(section):
    return sha256(section.SerializeToString(deterministic=True)).hexdigest()


def valid_id(key):
    require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", key), f"invalid ID {key!r}")


def validate_definition(d):
    key, kind = d.id, d.kind
    valid_id(key)
    require(kind in STRATEGIES, f"{key}: kind")
    rider = kind == "Rider"
    require(not d.shipping or kind in ("Rider", "Bike"), f"{key}: shipping availability")
    require(d.HasField("rider") == rider, f"{key}: rider profile")
    if rider:
        p = d.rider
        require(.05 <= p.coast_rate <= .25 and p.HasField("attack") and p.attack <= 300
                and p.HasField("defense") and p.defense <= 300 and p.signature in ("Standard", "Alternate"),
                f"{key}: invalid rider capabilities")
    if d.display_only:
        require(kind == "Bike" and not d.is_default and not any((d.contact, d.motion, d.anchors, d.actions)),
                f"{key}: display-only item cannot ride")
    else:
        require((d.contact, d.motion) == STRATEGIES[kind] and d.actions == kind+"Actions"
                and d.anchors == kind+"Proxy", f"{key}: missing or incompatible proxy capabilities")


def asset_tag(value):
    # The UE 5.9 source package embeds an asset registry entry with consecutive
    # length-prefixed object name and class path. Check the pair, not arbitrary
    # class mentions in the import table. This does not deserialize the mesh.
    data = value.encode("ascii")+b"\0"
    return len(data).to_bytes(4, "little")+data


def resources(d, v, checked):
    kind, key = d.kind, d.id
    require(v.name.strip() and len(v.name.encode()) <= 128 and v.name.isprintable() and len(v.size.encode()) <= 48
            and v.size.isprintable(), f"{key}: display text")
    require(v.HasField("card_slot") and v.card_slot < 69 and len(v.values) == 6 and
            all(-1000 <= x <= 1000 for x in v.values) and
            (v.score == 0 if d.display_only else 1 <= v.score <= 100), f"{key}: rating or card")
    bike, skis, rider = kind == "Bike", kind == "Skis", kind == "Rider"
    if bike and not d.display_only:
        require(0 < v.wheelbase_mm <= 3000 and -200 <= v.saddle_y <= 200 and 0 < v.saddle_z <= 200,
                f"{key}: bike preview")
    else:
        require(not any((v.wheelbase_mm, v.saddle_y, v.saddle_z)), f"{key}: unexpected bike preview")
    require(bool(v.size.strip()) == bike and (0 < v.length_mm <= 3000 if skis or kind == "Board"
            else v.length_mm == 0), f"{key}: dimensions")
    require((-200 <= v.boot_center <= 200 and 0 < v.boot_sole <= 100) if skis else
            not (v.boot_center or v.boot_sole), f"{key}: boot preview")
    require((bool(v.idle) and bool(v.idle_accent) and bool(v.atlas)) if rider else not (v.idle or v.idle_accent),
            f"{key}: idle mapping")
    require(not (bike and d.is_default) or v.atlas, f"{key}: missing home atlas")
    refs = {"mesh": v.mesh, **SHARED}
    for role in ("idle", "idle_accent", "atlas"):
        if path := getattr(v, role):
            refs[role] = path
    classes = dict(mesh="SkeletalMesh" if rider else "StaticMesh", idle="AnimSequence",
                   idle_accent="AnimSequence", atlas="Texture2D", cards="Texture2D", floor="Material", wall="Material")
    for role, ref in refs.items():
        folder = "UI/Selection" if role in SHARED or role == "atlas" else FOLDERS[kind]
        require(len(ref) <= 255 and ref.startswith("/Game/RidgeRide/"+folder+"/") and
                re.fullmatch(r"/Game/(?:[A-Za-z0-9_]+/)+([A-Za-z0-9_]+)\.\1", ref),
                f"{key}: invalid {role} reference {ref}")
        if (ref, classes[role]) in checked:
            continue
        checked.add((ref, classes[role]))
        source = generate.ROOT/"Content"/(ref[6:].split(".")[0]+".uasset")
        require(source.is_file() and source.stat().st_size, f"UE Cook required: {key}: missing {role} {ref}")
        entry = asset_tag(source.stem)+asset_tag("/Script/Engine."+classes[role])
        with source.open("rb") as stream:
            # Bound the preflight read to the registry header of these source assets.
            require(entry in stream.read(1024*1024), f"{key}: expected {classes[role]} for {role}: {ref}")
    if rider:
        require(len({v.mesh, v.idle, v.idle_accent}) == 3 and
                len({x.rsplit("/", 1)[0] for x in (v.mesh, v.idle, v.idle_accent)}) == 1,
                f"{key}: incompatible display clips")
    return refs


def inspect_catalog(payload):
    require(0 < len(payload) <= 4*1024*1024, "invalid catalog size")
    c = pb.Catalog.FromString(payload)
    c.DiscardUnknownFields()
    require(c.protocol == c.rules == 1 and c.SerializeToString(deterministic=True) == payload,
            "unknown fields or incompatible protocol/rules")
    defs, aliases, ids, defaults = {}, {}, set(), set()
    require(0 < len(c.definitions.items) <= 4096 and len(c.definitions.redirects) <= 4096, "catalog bounds")
    for d in c.definitions.items:
        validate_definition(d)
        require(d.id.lower() not in ids, f"duplicate ID {d.id}")
        ids.add(d.id.lower())
        defs[d.id] = d
        if d.is_default:
            require(d.kind not in defaults and (d.shipping or d.kind in ("Board", "Skis")), f"{d.id}: default")
            defaults.add(d.kind)
    require(defaults == STRATEGIES.keys() and list(defs) == sorted(defs), "missing default or unsorted definitions")
    for redirect in c.definitions.redirects:
        key, target = redirect.old_id, redirect.target
        valid_id(key)
        require(key.lower() not in ids and target in defs, f"duplicate or invalid redirect {key} -> {target}")
        ids.add(key.lower())
        aliases[key] = target
    inventory, paths, checked = [], set(), set()
    for v in c.presentation.items:
        d = defs.pop(v.id, None)
        require(d, f"duplicate or invalid display reference {v.id}")
        refs = resources(d, v, checked)
        paths.update(refs.values())
        inventory.append(dict(id=d.id, kind=d.kind, name=v.name, shipping=d.shipping, default=d.is_default,
                              display=True, proxy=not d.display_only, formal=False, resources=refs,
                              pending=(["ride capabilities"] if d.display_only else []) +
                                      ["race mesh", "calibrated anchors", "race action validation"],
                              contact=d.contact, motion=d.motion, anchors=d.anchors, actions=d.actions))
    require(not defs, "missing display references")
    require(c.equipment == version(c.definitions) and c.appearance == version(c.presentation), "content version mismatch")
    return dict(protocol=c.protocol, rules=c.rules, equipment=c.equipment, appearance=c.appearance,
                redirects=aliases, resources=sorted(paths), items=inventory)


def check_types(obj, message):
    # The protobuf constructor can silently coerce true to 1, null to absence,
    # and numeric strings or iterables to fields of unintended types.
    require(isinstance(obj, dict), f"expected object for {message.name}")
    for key, value in obj.items():
        field = message.fields_by_name.get(key)
        require(field, f"unexpected {message.name} field {key}")
        repeated = field.label == field.LABEL_REPEATED
        if repeated:
            require(isinstance(value, list), f"expected array for {key}")
        for x in value if repeated else [value]:
            if field.message_type:
                check_types(x, field.message_type)
            elif field.type == field.TYPE_DOUBLE:
                require(type(x) in (float, int), f"expected number for {key}")
            elif field.type == field.TYPE_UINT32:
                require(type(x) is int, f"expected integer for {key}")
            elif field.type == field.TYPE_BOOL:
                require(type(x) is bool, f"expected boolean for {key}")
            else:
                require(type(x) is str, f"expected string for {key}")


def compile_catalog(root: Path) -> bytes:
    src = json.loads((root/SOURCE).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    require(src.keys() == {"protocol", "rules", "items", "redirects"} and
            type(src["protocol"]) is type(src["rules"]) is int and
            isinstance(src["items"], list) and isinstance(src["redirects"], list), "invalid catalog fields")
    c = pb.Catalog(protocol=src["protocol"], rules=src["rules"])
    for row in src["items"]:
        require(isinstance(row, dict) and {"id", "kind", "display"} <= row.keys(), "missing item fields")
        require(all(type(row.get(k)) is bool for k in ("shipping", "is_default", "display_only")),
                "explicit boolean availability required")
        display = row.pop("display")
        check_types(row, pb.Definition.DESCRIPTOR)
        check_types(display, pb.Display.DESCRIPTOR)
        c.presentation.items.add(id=row["id"], **display)
    for row in sorted(src["items"], key=lambda x: x["id"]):
        c.definitions.items.add(**row)
    for redirect in src["redirects"]:
        check_types(redirect, pb.Redirect.DESCRIPTOR)
        require("old_id" in redirect, "missing redirect ID")
    for redirect in sorted(src["redirects"], key=lambda x: x["old_id"]):
        c.definitions.redirects.add(**redirect)
    c.equipment, c.appearance = version(c.definitions), version(c.presentation)
    payload = c.SerializeToString(deterministic=True)
    inspect_catalog(payload)
    return payload


def diff(old: bytes, new: bytes) -> dict:
    """Resolve each old ID directly. No alias chains or silent fallback to a default."""
    before, after = inspect_catalog(old), inspect_catalog(new)
    a, b = pb.Catalog.FromString(old), pb.Catalog.FromString(new)
    prior = {d.id: d for d in a.definitions.items}
    current = {d.id: d for d in b.definitions.items}
    aliases = after["redirects"]
    for key, d in prior.items():
        target = aliases.get(key, key)
        d.id = target
        require(current.get(target) == d, f"{key}: incompatible gameplay or availability, full code rebuild required")
    for key, target in before["redirects"].items():
        require(aliases.get(key) == aliases.get(target, target), f"{key}: lost redirect")
    views = {v.id: v for v in a.presentation.items}
    return dict(added=sorted(current.keys()-prior.keys()), redirects=aliases,
                display=[v.id for v in b.presentation.items if v.id in views and views[v.id] != v],
                reordered=list(views) != [v.id for v in b.presentation.items if v.id in views],
                appearanceOnly=before["equipment"] == after["equipment"] and before["appearance"] != after["appearance"])
