"""Run with UnrealEditor-Cmd -run=pythonscript -EnablePlugins=PythonScriptPlugin."""

import argparse
import json
import struct
import sys
from pathlib import Path

import unreal


def bike_decals(source, mesh):
    """Rebuild the thin printed decals whose glTF AlphaMode pin Interchange cannot resolve."""
    with source.open("rb") as stream:
        stream.seek(12)
        size, kind = struct.unpack("<I4s", stream.read(8))
        if kind != b"JSON":
            raise ValueError(source)
        gltf = json.loads(stream.read(size))
    graph = unreal.MaterialEditingLibrary
    by_name = {
        str(s.material_slot_name): s.material_interface
        for s in mesh.get_editor_property("static_materials")
    }
    for item in gltf["materials"]:
        if item.get("alphaMode") != "BLEND":
            continue
        mat = by_name[item["name"].replace(" ", "_")]
        pbr = item["pbrMetallicRoughness"]
        index = gltf["textures"][pbr["baseColorTexture"]["index"]]["source"]
        folder = mat.get_path_name().rsplit("/", 1)[0]
        texture = unreal.EditorAssetLibrary.load_asset(
            folder + "/" + gltf["images"][index]["name"]
        )
        if not isinstance(texture, unreal.Texture2D):
            raise TypeError(f"Missing decal for {item['name']}")
        graph.delete_all_material_expressions(mat)
        mat.set_editor_property("use_material_attributes", False)
        mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        mat.set_editor_property("opacity_mask_clip_value", 0.45)
        mat.set_editor_property("two_sided", True)
        sample = graph.create_material_expression(
            mat, unreal.MaterialExpressionTextureSample, -500, -200
        )
        sample.set_editor_property("texture", texture)
        rough = graph.create_material_expression(
            mat, unreal.MaterialExpressionConstant, -270, 40
        )
        rough.set_editor_property("r", pbr["roughnessFactor"])
        props = unreal.MaterialProperty
        for node, output, pin in [
            (sample, "RGB", props.MP_BASE_COLOR),
            (sample, "A", props.MP_OPACITY_MASK),
            (rough, "", props.MP_ROUGHNESS),
        ]:
            if not graph.connect_material_property(node, output, pin):
                raise RuntimeError(f"Failed to link {pin} on {mat.get_name()}")
        # The commandlet also runs on NullRHI. Compile on load in the editor preview.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bikes", nargs="+", choices=[f"Bike{i:02}" for i in range(1, 41)]
    )
    args = parser.parse_args(sys.argv[1:])
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    model_dir = Path(unreal.Paths.project_dir()).resolve() / "Assets"
    for asset in args.bikes or ("Rider01", "Rider11", "Bike01", "Bike02"):
        category = "Characters" if asset.startswith("Rider") else "Vehicles/Bikes"
        destination = f"/Game/RidgeRide/{category}/{asset}"
        path = f"{destination}/{asset}"
        source = model_dir / category / asset / "Export" / f"{asset}.glb"

        pipeline = unreal.InterchangeGenericAssetsPipeline()
        pipeline.set_editor_property("asset_name", asset)
        pipeline.set_editor_property("use_source_name_for_asset", True)
        mesh = pipeline.get_editor_property("mesh_pipeline")
        mesh.set_editor_property(
            "combine_static_meshes_behavior",
            unreal.InterchangeCombineStaticMeshesBehavior.ALL,
        )
        mesh.set_editor_property("import_skeletal_meshes", False)
        mesh.set_editor_property("collision", False)
        if asset.startswith("Bike"):
            # SM5 preview scenes would otherwise display a heavily reduced fallback mesh.
            mesh.set_editor_property("build_nanite", False)
            pipeline.get_editor_property("animation_pipeline").set_editor_property(
                "import_animations", False
            )
            materials = pipeline.get_editor_property("material_pipeline")
            materials.get_editor_property("texture_pipeline").set_editor_property(
                "allow_non_power_of_two", True
            )

        params = unreal.ImportAssetParameters()
        params.set_editor_property("is_automated", True)
        if asset.startswith("Bike"):
            params.set_editor_property("replace_existing", True)
        params.set_editor_property("destination_name", asset)
        params.set_editor_property(
            "override_pipelines", [unreal.SoftObjectPath(pipeline.get_path_name())]
        )
        if not manager.import_asset(
            destination, manager.create_source_data(str(source)), params
        ):
            raise RuntimeError(f"Could not import {source}")
        imported = unreal.EditorAssetLibrary.load_asset(path)
        if not isinstance(imported, unreal.StaticMesh):
            raise TypeError(f"Expected a combined static mesh at {path}")
        if asset.startswith("Bike"):
            for i, slot in enumerate(imported.get_editor_property("static_materials")):
                local = f"{destination}/Materials/{slot.material_slot_name}"
                if unreal.EditorAssetLibrary.does_asset_exist(local):
                    imported.set_material(
                        i, unreal.EditorAssetLibrary.load_asset(local)
                    )
                    continue
                if (
                    not slot.material_interface
                    or not slot.material_interface.get_path_name().startswith(
                        destination + "/"
                    )
                ):
                    raise RuntimeError(
                        f"{asset} missing local material {slot.material_slot_name}"
                    )
            if asset == "Bike01":
                bike_decals(source, imported)
        if not unreal.EditorAssetLibrary.save_directory(
            destination, only_if_is_dirty=True
        ):
            raise RuntimeError(f"Could not save {destination}")
        unreal.log(
            f"Ridge selection imported {asset}, bounds {imported.get_bounding_box()}"
        )


if __name__ == "__main__":
    main()
