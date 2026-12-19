"""Run with UnrealEditor-Cmd -run=pythonscript -script=... (editor only)."""
import unreal as ue

folder = "/Game/RidgeRide/Environment/Materials"
name = "M_Relief"
if not ue.EditorAssetLibrary.does_asset_exist(folder+"/"+name):
    tools = ue.AssetToolsHelpers.get_asset_tools()
    mat = tools.create_asset(name, folder, ue.Material, ue.MaterialFactoryNew())
    graph = ue.MaterialEditingLibrary
    color = graph.create_material_expression(mat, ue.MaterialExpressionVertexColor, -360, 0)
    if not graph.connect_material_property(color,"",ue.MaterialProperty.MP_BASE_COLOR):
        raise RuntimeError("Vertex color not connected")
    rough = graph.create_material_expression(mat, ue.MaterialExpressionConstant, -360, 240)
    rough.set_editor_property("r",.91)
    graph.connect_material_property(rough,"",ue.MaterialProperty.MP_ROUGHNESS)
    graph.recompile_material(mat)
    ue.EditorAssetLibrary.save_loaded_asset(mat)
