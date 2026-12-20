"""Compile placements to independent render and simulation streams. Distances in metres."""
from math import cos, sin, radians, isfinite
import re
from struct import pack
from environment import ROOT, object_path, read_json, require

ASSETS = ROOT / "Assets"
GROUND = "Natural Packed Fast Ripple Trail Gravel Powder Grass Scree".split()
FEATURES = "Tape Crate Rock Boulder Log Stump RootBall Root Ice IceFin Fence".split()


# World and local coordinates use the same finite domain as the native reader.
MAX_CM = 4_000_000
INT32_MAX = (1 << 31) - 1
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,95}")


def valid_name(name):
    return isinstance(name, str) and IDENTIFIER.fullmatch(name) and name.lower() != "none"


def fnv64(data, value=14695981039346656037):
    for octet in data:
        value = ((value ^ octet) * 1099511628211) & 0xffffffffffffffff
    return value


def stable_id(name):
    require(valid_name(name), f"Invalid object identifier {name!r}")
    return fnv64(name.lower().encode("ascii"))


def legacy_part_id(role, xyz_cm, indices):
    # The local geometry includes the authored part offset, but no instance transform.
    value = 14695981039346656037
    for n in xyz_cm:
        value = fnv64(pack("<q", round(n * 1_000_000)), value)
    for index in indices:
        value = fnv64(pack("<I", index), value)
    return f"{role}_{value:016x}"


def placement(row):
    require(isinstance(row, dict) and row.keys() == {"id","object","positionM","yaw"},
            "Unexpected placement field")
    number = stable_id(row["id"])
    require(valid_name(row["object"]), "Invalid object reference")
    vector(row["positionM"])
    yaw = row["yaw"]
    require(type(yaw) in (int, float) and isfinite(yaw) and abs(yaw) <= 360, "Invalid yaw")
    return number


def vector(v, positive=False):
    require(isinstance(v, (list, tuple)) and len(v) == 3 and
            all(type(x) in (int, float) and abs(x) <= MAX_CM / 100 and
                (not positive or x > 0) for x in v), f"Invalid vector {v}")
    return v


def mesh(shape):
    if set(shape) == {"box"}:
        x, y, h = vector(shape["box"], True)
        vertices = [[a*x/2, b*y/2, z] for z in (0, h) for b in (-1, 1) for a in (-1, 1)]
        faces = [[0,2,1],[2,3,1],[4,5,6],[6,5,7],[0,1,4],[4,1,5],
                 [2,6,3],[6,7,3],[0,4,2],[4,6,2],[1,3,5],[5,3,7]]
    elif set(shape) == {"section", "width"}:
        w = shape["width"]/2
        require(0 < w < 500, "Bad section width")
        vertices, faces = [], []
        for x, z in shape["section"]:
            i = len(vertices)
            if i:
                require(x > vertices[-1][0], "Section folds back")
                faces.extend([[i-2,i,i-1],[i-1,i,i+1]])
            vertices.extend([[x,-w,z],[x,w,z]])
    else:
        require(set(shape) == {"vertices", "faces"}, "Unknown geometry")
        vertices, faces = shape["vertices"], shape["faces"]
    require(faces and 3 * len(faces) <= INT32_MAX and 3 * len(vertices) <= INT32_MAX,
            "Empty geometry or repeated field exceeds int32")
    for v in vertices:
        vector(v)
    for face in faces:
        require(len(face) == 3 and all(type(i) is int and 0 <= i < len(vertices) for i in face), "Invalid index")
        a, b, c = (vertices[i] for i in face)
        u, v = ([q-p for p,q in zip(a,t)] for t in (b,c))
        require(sum((u[i]*v[i-1]-v[i]*u[i-1])**2 for i in range(3)) > 1e-14, "Degenerate triangle")
    return vertices, faces


def profiles():
    materials = read_json(ASSETS/"Physics/Materials.json")
    for name, m in materials.items():
        require(set(m) == {"resistance","grip","hardness","dragPerM"} and
                0 <= m["resistance"] <= 2000 and 0 <= m["grip"] <= 3 and
                0 <= m["hardness"] <= 5 and 0 <= m["dragPerM"] <= 10, f"Bad material {name}")
    features = read_json(ASSETS/"Physics/TrailProfiles.json")
    require(set(features) == set(FEATURES), "Trail type mismatch")
    for key, f in features.items():
        require(f["mode"] in ("post","strike","slow") and 1 <= f["posts"] <= 16 and
                type(f["posts"]) is int and type(f["continuous"]) is bool and
                0 < f["radiusCm"] <= 500 and 0 <= f["heightScale"] <= 1 and
                0 <= f["taper"] <= 1 and 0 <= f["retention"] <= 1, f"Bad profile {key}")
    names = GROUND + sorted(set(materials)-set(GROUND))
    return dict(materials=[dict(name=n, **materials[n]) for n in names],
                features=[features[n] for n in FEATURES], bodies=[], visuals=[])


def compile_objects(folder, source, out, workspace=ROOT, *, compact=False):
    path = (folder/source).resolve()
    require(path.is_relative_to(folder.resolve()) and path.suffix == ".json", "Placement outside map")
    out["placements"] = read_json(path)
    rows = out["placements"]
    require(isinstance(rows, list) and len(rows) <= INT32_MAX, "Invalid placement array")
    if compact:
        # Production emits each template once. Expanded rows are only for verification oracles.
        out["part_ids"] = []
        compile_rows(templates(rows), out, workspace, part_ids=out["part_ids"])
    else:
        compile_rows(rows, out, workspace)


def templates(rows):
    keys = set()
    for row in rows:
        require(isinstance(row, dict) and valid_name(row.get("object")), "Invalid object reference")
        keys.add(row["object"])
    require(len({k.lower() for k in keys}) == len(keys), "Duplicate definition ID")
    return [dict(id=k, object=k, positionM=[0,0,0], yaw=0) for k in sorted(keys)]


def compile_rows(rows, out, workspace=ROOT, *, part_ids=None):
    shapes = read_json(ASSETS/"Collision/Shapes.json")
    shoulders = read_json(ASSETS/"Roads/Shoulders/Sections.json")
    require(shapes.keys().isdisjoint(shoulders), "Duplicate shape")
    shapes.update(shoulders)
    geometry = {k: mesh(v) for k,v in shapes.items()}
    definitions = workspace/"Assets/WorldObjects/Definitions.json"
    objects = read_json(definitions if definitions.exists() else ASSETS/"WorldObjects/Definitions.json")
    views = read_json(ASSETS/"Environment/Catalog/Visuals.json")
    art = read_json(ASSETS/"Environment/Catalog/Assets.json")
    materials = {m["name"] for m in out["materials"]}
    ids = set()
    for row in rows:
        number = placement(row)
        name = row["id"]
        require(number and number not in ids, f"Duplicate or conflicting instance {name}")
        ids.add(number)
        origin = row["positionM"]
        yaw = row["yaw"]
        require(row["object"] in objects, f"{name}: unknown definition {row['object']}")
        c, s = cos(radians(yaw)), sin(radians(yaw))
        obj = objects[row["object"]]
        require(set(obj) == {"visual","parts"}, "Bad object definition")

        def transform(part):
            vertices, faces = geometry[part["shape"]]
            dx, dy, dz = vector(part.get("offsetM", [0,0,0]))
            points = [[round(100*t,6) for t in (origin[0]+c*(x+dx)-s*(y+dy),
                      origin[1]+s*(x+dx)+c*(y+dy),origin[2]+z+dz)] for x,y,z in vertices]
            require(all(abs(x) <= MAX_CM for point in points for x in point), f"{name}: position outside domain")
            return dict(vertices=points, indices=[i for f in faces for i in f])

        explicit = set()
        for part in obj["parts"]:
            require({"role","material","shape"} <= set(part) <= {"role","material","offsetM","shape","id"} and
                    part["role"] in ("solid","support","volume"), "Unknown contact role")
            if "id" in part:
                number = stable_id(part["id"])
                require(number and number not in explicit, f"{name}: duplicate or conflicting part {part['id']}")
                explicit.add(number)
            if part_ids is not None:
                part_ids.append(part.get("id"))
            if part["role"] == "volume":
                require("box" in shapes[part["shape"]], "Volumes require boxes")
            require(part["material"] in materials, f"{name}: unknown material")
            out["bodies"].append(dict(id=name, role=part["role"], material=part["material"],
                                      **transform(part)))
        if not obj["visual"]:
            continue
        require(obj["visual"] in views, f"{name}: missing visual definition {obj['visual']}")
        view = views[obj["visual"]]
        if "mesh" in view:
            require(view["mesh"] in art, f"{name}: missing asset registration {view['mesh']}")
            asset = art[view["mesh"]]
            require(asset["status"] == "mesh", "Missing static mesh")
            package = object_path("/Game/RidgeRide/Environment/" + asset["mesh"])
            out["visuals"].append(dict(id=name, mesh=package, origin=[x*100 for x in origin],
                                       yaw=yaw, size=[x*100 for x in vector(view["sizeM"],True)]))
        else:
            for panel in view["panels"]:
                require(min(vector(panel["color"])) >= 0, "Negative color")
                out["visuals"].append(dict(id=name, color=panel["color"], **transform(panel)))
