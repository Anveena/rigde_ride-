"""Import the selection backdrop and Blender turntables with UI sampling settings."""

from pathlib import Path

import unreal


def main():
    project = Path(unreal.Paths.project_dir()).resolve()
    atlases = Path(unreal.Paths.project_saved_dir()).resolve() / "SelectionAtlases"
    sources = [atlases / f"{asset}Turntable.png" for asset in ("Rider01", "Rider11", "Bike01", "Bike02")]
    sources.append(project / "Assets/UI/Images/FrontEnd" / "AlpineOverlook.png")
    sources.append(project / "Assets/UI/Images/FrontEnd" / "T_AlpineWindow.png")
    cards = project / "Assets/UI/Images/FrontEnd/T_LoadoutCards.png"
    if "-CardsOnly" in unreal.SystemLibrary.get_command_line():
        sources = [cards]
    else:
        sources.append(cards)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    folder = "/Game/RidgeRide/UI/Selection/Turntables"
    for source in sources:
        task = unreal.AssetImportTask()
        task.filename = str(source)
        task.destination_path = folder
        task.automated = True
        task.replace_existing = True
        tools.import_asset_tasks([task])
        texture = unreal.EditorAssetLibrary.load_asset(f"{folder}/{source.stem}")
        if not isinstance(texture, unreal.Texture2D):
            raise RuntimeError(f"Could not import {source}")
        texture.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        texture.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        texture.set_editor_property("never_stream", True)
        unreal.EditorAssetLibrary.save_loaded_asset(texture, only_if_is_dirty=False)


if __name__ == "__main__":
    main()
