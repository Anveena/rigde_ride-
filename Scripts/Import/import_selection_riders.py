"""Import rigged rider display assets and idle clips with UnrealEditor-Cmd."""

import argparse
from pathlib import Path
import sys

import unreal


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sources", type=Path, nargs="+")
    args = parser.parse_args(sys.argv[1:])
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    assets = unreal.EditorAssetLibrary

    for source in args.sources:
        mesh_name = source.stem
        model = mesh_name.removesuffix("Display")
        if model == mesh_name or not source.is_file():
            raise ValueError(f"Expected a RiderXXDisplay GLB at {source}")
        folder = f"/Game/RidgeRide/Characters/{model}/Display"

        pipeline = unreal.InterchangeGenericAssetsPipeline()
        pipeline.set_editor_property("asset_name", mesh_name)
        pipeline.set_editor_property("use_source_name_for_asset", True)
        meshes = pipeline.get_editor_property("mesh_pipeline")
        meshes.set_editor_property("import_static_meshes", False)
        meshes.set_editor_property("import_skeletal_meshes", True)
        meshes.set_editor_property("create_physics_asset", False)
        pipeline.get_editor_property("animation_pipeline").set_editor_property("import_animations", True)
        materials = pipeline.get_editor_property("material_pipeline")
        materials.set_editor_property("material_import", unreal.InterchangeMaterialImportOption.IMPORT_AS_MATERIALS)
        materials.get_editor_property("texture_pipeline").set_editor_property("allow_non_power_of_two", True)

        params = unreal.ImportAssetParameters()
        params.set_editor_property("is_automated", True)
        params.set_editor_property("destination_name", mesh_name)
        params.set_editor_property("override_pipelines", [unreal.SoftObjectPath(pipeline.get_path_name())])
        if not manager.import_asset(folder, manager.create_source_data(str(source.resolve())), params):
            raise RuntimeError(f"Could not import {source}")

        mesh = assets.load_asset(f"{folder}/{mesh_name}")
        if not isinstance(mesh, unreal.SkeletalMesh):
            raise RuntimeError(f"Expected a skeletal display mesh at {folder}/{mesh_name}")
        for slot in mesh.get_editor_property("materials"):
            material = slot.get_editor_property("material_interface")
            if isinstance(material, unreal.Material) and material.get_path_name().startswith(folder + "/"):
                unreal.MaterialEditingLibrary.set_material_usage(material, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH)
        for name in (model + "Idle", model + "IdleAccent"):
            path = f"{folder}/{mesh_name}{name}"
            if not assets.does_asset_exist(path):
                path = f"{folder}/{name}"
            clip = assets.load_asset(path)
            if not isinstance(clip, unreal.AnimSequence) or clip.get_play_length() <= 0:
                raise RuntimeError(f"Expected an animation at {path}")
        assets.save_directory(folder, only_if_is_dirty=False)
        unreal.log(f"Imported {mesh_name} and both selection animations")


if __name__ == "__main__":
    main()
