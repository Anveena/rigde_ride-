"""Run via UE Python after prepare_snow_selection.py. Use --verify in a fresh process."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import unreal as ue

ROOT = Path(ue.Paths.project_dir()).resolve()
STAGE = ROOT / "Saved/Temp/SnowSelection"
LIB = ue.EditorAssetLibrary


def import_mesh(name, dest):
    manager = ue.InterchangeManager.get_interchange_manager_scripted()
    pipe = ue.InterchangeGenericAssetsPipeline()
    pipe.set_editor_property("asset_name", name)
    pipe.set_editor_property("use_source_name_for_asset", True)
    pipe.get_editor_property("material_pipeline").get_editor_property(
        "texture_pipeline"
    ).set_editor_property("allow_non_power_of_two", True)
    pipe.get_editor_property("animation_pipeline").set_editor_property("import_animations", False)
    mesh = pipe.get_editor_property("mesh_pipeline")
    mesh.set_editor_property(
        "combine_static_meshes_behavior", ue.InterchangeCombineStaticMeshesBehavior.ALL
    )
    mesh.set_editor_property("import_skeletal_meshes", False)
    mesh.set_editor_property("build_nanite", False)
    mesh.set_editor_property("collision", False)
    args = ue.ImportAssetParameters()
    args.set_editor_property("is_automated", True)
    args.set_editor_property("destination_name", name)
    args.set_editor_property("replace_existing", True)
    args.set_editor_property("override_pipelines", [ue.SoftObjectPath(pipe.get_path_name())])
    src = STAGE / (name + ".glb")
    if not manager.import_asset(dest, manager.create_source_data(str(src)), args):
        raise RuntimeError(str(src))


def textures(material):
    lib = ue.MaterialEditingLibrary
    found = set()
    pending = [
        lib.get_material_property_input_node(material, q)
        for q in (ue.MaterialProperty.MP_BASE_COLOR, ue.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    ]
    visited = set()
    while pending:
        node = pending.pop()
        if not node or node in visited:
            continue
        visited.add(node)
        if (
            node.get_class()
            .get_name()
            .startswith(("MaterialExpressionTextureSample", "MaterialExpressionTextureObject"))
        ):
            texture = node.get_editor_property("texture")
            if texture:
                found.add(texture.get_path_name())
        pending.extend(lib.get_inputs_for_material_expression(material, node))
    return found


def inspect(name, dest):
    mesh = LIB.load_asset(f"{dest}/{name}")
    if not isinstance(mesh, ue.StaticMesh):
        raise TypeError(f"Expected static mesh at {dest}/{name}")
    used = {}
    slots = mesh.get_editor_property("static_materials")
    for slot in slots:
        mat = slot.material_interface
        if not isinstance(mat, ue.Material) or not mat.get_path_name().startswith(dest + "/M_"):
            raise RuntimeError(f"{name} invalid local material {mat}")
        refs = textures(mat)
        if refs:
            used[mat.get_name()] = sorted(refs)
    refs = {t for ts in used.values() for t in ts}
    if len(used) != 2 or len(refs) != 2 or not all(t.startswith(dest + "/T_") for t in refs):
        raise RuntimeError(f"{name} invalid texture references {used}")
    box = mesh.get_bounding_box()
    size = box.max - box.min
    return {
        "size_cm": [size.x, size.y, size.z],
        "triangles": mesh.get_num_triangles(0),
        "slots": len(slots),
        "bindings": used,
    }


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--ids", nargs="+")
    parser.add_argument("--batch", required=True)
    args = parser.parse_args(sys.argv[1:])
    if args.verify and args.replace:
        parser.error("--verify cannot replace existing assets")
    if not args.batch or Path(args.batch).name != args.batch or args.batch == "..":
        parser.error("Expected a batch directory name")
    report = ROOT / "Saved/Reports/Assets/SnowCatalog" / args.batch
    report.mkdir(exist_ok=True, parents=True)
    baseline = report / "import.json"
    expected = json.loads(baseline.read_text(encoding="utf8")) if args.verify else {}
    if not args.verify and baseline.exists():
        parser.error("Use a fresh batch for each import")
    records = {}
    sources = json.loads((STAGE / "sources.json").read_text(encoding="utf8"))
    for item in args.ids or (expected if args.verify else sources):
        kind = "Skis" if item.startswith("Ski") else "Snowboards"
        original = ROOT / "Assets/Vehicles" / kind / item / "Export" / (item + ".glb")
        digest = hashlib.sha256(original.read_bytes()).hexdigest()
        if digest != sources[item]:
            raise RuntimeError(f"Rebuild staged GLBs for {item}")
        name = "SM_" + item
        dest = f"/Game/RidgeRide/Vehicles/{kind}/{item}"
        exists = LIB.does_asset_exist(dest + "/" + name)
        write = not args.verify and (args.replace or not exists)
        if write:
            import_mesh(name, dest)
        row = inspect(name, dest)
        if write and not LIB.save_directory(dest, only_if_is_dirty=False):
            raise RuntimeError("Failed to save " + dest)
        row.update(source_sha256=digest, path=dest + "/" + name)
        if args.verify and row != expected[item]:
            raise RuntimeError(f"Reload for {item} differs from {baseline}: {row}")
        records[item] = row
        (report / ("reload.json" if args.verify else "import.json")).write_text(
            json.dumps(records, indent=2), encoding="utf8"
        )
        ue.log(f"Snow selection {item}: {row}")


if __name__ == "__main__":
    run()
