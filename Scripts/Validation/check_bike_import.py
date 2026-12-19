"""Read the saved selection meshes in a fresh UE Python commandlet."""

import hashlib
import html
import json
import struct
from itertools import product
from pathlib import Path

import unreal

ROOT = Path(unreal.Paths.project_dir()).resolve()
REPORT = ROOT / "Saved/Reports/Assets/BikeImport"


def source_geometry(data):
    """Transform the glTF accessor boxes through the neutral assembly hierarchy."""
    corners = []
    triangles = 0

    def walk(index, parents):
        nonlocal triangles
        node = data["nodes"][index]
        if "matrix" in node:
            raise ValueError("Expected TRS nodes in the bike export")
        transforms = [node, *parents]
        for child in node.get("children", []):
            walk(child, transforms)
        if "mesh" not in node:
            return
        for part in data["meshes"][node["mesh"]]["primitives"]:
            triangles += data["accessors"][part["indices"]]["count"] // 3
            box = data["accessors"][part["attributes"]["POSITION"]]
            for point in product(*zip(box["min"], box["max"])):
                for parent in transforms:
                    scaled = [
                        a * b for a, b in zip(point, parent.get("scale", (1, 1, 1)))
                    ]
                    if "rotation" in parent:
                        rotated = unreal.Quat(*parent["rotation"]).rotate_vector(
                            unreal.Vector(*scaled)
                        )
                        scaled = (rotated.x, rotated.y, rotated.z)
                    point = [
                        a + b
                        for a, b in zip(scaled, parent.get("translation", (0, 0, 0)))
                    ]
                corners.append((point[0] * 100, point[2] * 100, point[1] * 100))

    for index in data["scenes"][data.get("scene", 0)]["nodes"]:
        walk(index, [])
    return triangles, [max(c) - min(c) for c in zip(*corners)]


def inspect(name):
    folder = f"/Game/RidgeRide/Vehicles/Bikes/{name}"
    mesh = unreal.EditorAssetLibrary.load_asset(f"{folder}/{name}")
    if not isinstance(mesh, unreal.StaticMesh):
        raise TypeError(f"{name} static mesh not found")
    source = ROOT / f"Assets/Vehicles/Bikes/{name}/Export/{name}.glb"
    blob = source.read_bytes()
    data = json.loads(blob[20 : 20 + struct.unpack_from("<I", blob, 12)[0]])
    count, expected = source_geometry(data)
    box = mesh.get_bounding_box()
    size = box.max - box.min
    dims = [size.x, size.y, size.z]
    errors = []
    for part in data["meshes"]:
        for primitive in part["primitives"]:
            material = data["materials"][primitive["material"]]
            if "normalTexture" in material and not {"TEXCOORD_0", "TANGENT"} <= set(
                primitive["attributes"]
            ):
                errors.append(f"Missing tangent or UV on {part['name']}")
    if (
        Path(
            mesh.get_editor_property("asset_import_data").get_first_filename()
        ).resolve()
        != source
    ):
        errors.append("Unexpected import source")
    if max(abs(a - b) for a, b in zip(dims, expected)) > 0.05:
        errors.append(f"Bounds differ from {expected}")
    if name != "Bike14" and abs(box.min.z) > 0.05:
        errors.append("Tyre ground level")
    triangles = mesh.get_num_triangles(0)
    if not 0.999 * count <= triangles <= count:
        errors.append("Triangle count")
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    options = unreal.AssetRegistryDependencyOptions(
        include_hard_package_references=True
    )
    materials = {}
    for slot in mesh.get_editor_property("static_materials"):
        key = str(slot.material_slot_name)
        mat = slot.material_interface
        if (
            not mat
            or not mat.get_path_name().startswith(folder + "/")
            or mat.get_name() != key
        ):
            errors.append(f"Material binding {key}")
            continue
        package = mat.get_path_name().split(".")[0]
        deps = registry.get_dependencies(package, options) or []
        materials[key] = [
            str(p).split("/")[-1] for p in deps if str(p).startswith(folder + "/")
        ]
    if mesh.get_num_sections(0) != len(data["materials"]):
        errors.append("Section count")
    for mat in data["materials"]:
        key = mat["name"].replace(" ", "_")
        if key not in materials:
            errors.append(f"Missing {key}")
            continue
        pbr = mat["pbrMetallicRoughness"]
        for tex in (
            mat.get("normalTexture"),
            pbr.get("baseColorTexture"),
            pbr.get("metallicRoughnessTexture"),
        ):
            if tex:
                image = data["images"][data["textures"][tex["index"]]["source"]]["name"]
                if not any(p == image or p == image + "1" for p in materials[key]):
                    errors.append(f"{key} missing {image}")
    return {
        "id": name,
        "source_sha256": hashlib.sha256(blob).hexdigest(),
        "size_cm": [round(v, 4) for v in dims],
        "lowest_z_cm": round(box.min.z, 5),
        "source_triangles": count,
        "triangles": triangles,
        "slots": materials,
        "errors": errors,
    }


def write_gallery(rows):
    cards = []
    for row in rows:
        name = row["id"]
        title = (
            (ROOT / "Assets/Vehicles/Bikes" / name / "README.md")
            .read_text(encoding="utf-8-sig")
            .splitlines()[0]
        )
        size = " × ".join(f"{v:.1f}" for v in row["size_cm"])
        delta = row["triangles"] - row["source_triangles"]
        note = f"　与 GLB 相差 {delta:+} 面" if delta else ""
        if name == "Bike14":
            note += "　车架组"
        failures = html.escape("、".join(row["errors"]))
        cards.append(f"""
        <article id="{name}"><h2>{html.escape(title.lstrip("# "))}</h2>
        <div><a href="{name}-Drive.png"><img loading="lazy" src="{name}-Drive.png" alt="{name} 传动侧"></a>
        <a href="{name}.png"><img loading="lazy" src="{name}.png" alt="{name} 预览初始角度"></a></div>
        <p>{size} cm　·　{row["triangles"]:,} 个三角形　·　{len(row["slots"])} 个材质槽{note}</p>
        <strong>{failures}</strong></article>""")
    page = (
        """<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>UE 自行车导入复核</title>
    <style>body{font:16px/1.5 system-ui,sans-serif;margin:auto;padding:3vw;max-width:1400px;background:#10171c;color:#eee}
    article{margin:2em 0;border-top:1px solid #435058}h2{font-size:18px}p{color:#cbdae0}a{color:#94e7cf}
    div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:8px}
    img{display:block;background:#eee;width:100%;aspect-ratio:4/3}strong{color:#ffae97}</style>
    <h1>UE 5.9 自行车预览</h1><p>左图为传动侧，右图为选车预览初始角度。点击图片打开原图。
    尺寸按宽、长、高排列。静态网格仅供展示，动态装配和比赛接地另行验收。</p>
    <a href="import.json">尺寸与材质记录</a>"""
        + "".join(cards)
        + "</html>"
    )
    (REPORT / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    REPORT.mkdir(parents=True, exist_ok=True)
    unreal.AssetRegistryHelpers.get_asset_registry().wait_for_completion()
    rows = [inspect(f"Bike{i:02}") for i in range(1, 41)]
    (REPORT / "import.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    write_gallery(rows)
    failures = [row["id"] for row in rows if row["errors"]]
    if failures:
        raise RuntimeError(f"Check import.json for {failures}")
    unreal.log(f"Verified {len(rows)} bike preview assets")
