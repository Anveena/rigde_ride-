"""Compile placements to independent render and simulation streams. Distances in metres."""
from math import cos, sin, radians, isfinite
import re
from environment import ROOT, object_path, read_json, require

ASSETS = ROOT / "Assets"
GROUND = "Natural Packed Fast Ripple Trail Gravel Powder Grass Scree".split()
FEATURES = "Tape Crate Rock Boulder Log Stump RootBall Root Ice IceFin Fence".split()


def vector(v, positive=False):
    require(len(v) == 3 and all(type(x) in (int, float) and isfinite(x) and
            (-20000 if not positive else 0) < x < 20000 for x in v), f"Invalid vector {v}")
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
    require(faces and len(faces) <= 100000, "Invalid triangle count")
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


def compile_objects(folder, source, out, workspace=ROOT):
    path = (folder/source).resolve()
    require(path.is_relative_to(folder.resolve()) and path.suffix == ".json", "Placement outside map")
    out["placements"] = read_json(path)
    compile_rows(out["placements"],out,workspace)


def compile_rows(rows, out, workspace=ROOT):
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
        require(set(row) == {"id","object","positionM","yaw"}, "Unexpected placement field")
        name = row["id"]
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) and len(name)<=96 and name.lower() not in ids and name.lower()!="none", "Invalid instance")
        ids.add(name.lower())
        origin = vector(row["positionM"])
        yaw = row["yaw"]
        require(isfinite(yaw) and abs(yaw) <= 360, "Invalid yaw")
        c, s = cos(radians(yaw)), sin(radians(yaw))
        obj = objects[row["object"]]
        require(set(obj) == {"visual","parts"}, "Bad object definition")

        def transform(part):
            vertices, faces = geometry[part["shape"]]
            dx, dy, dz = vector(part.get("offsetM", [0,0,0]))
            points = [[round(100*t,6) for t in (origin[0]+c*(x+dx)-s*(y+dy),
                      origin[1]+s*(x+dx)+c*(y+dy),origin[2]+z+dz)] for x,y,z in vertices]
            return dict(vertices=points, indices=[i for f in faces for i in f])

        for part in obj["parts"]:
            require(set(part) <= {"role","material","offsetM","shape"} and
                    part["role"] in ("solid","support","volume"), "Unknown contact role")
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
                out["visuals"].append(dict(id=name, color=vector(panel["color"]), **transform(panel)))
