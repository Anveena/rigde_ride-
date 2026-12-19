"""Map-specific grass response. Reuse J01's atlas without editing earlier passes."""
import unreal as ue

folder='/Game/RidgeRide/Environment/Field'
name='M_TraverseGrass'
lib=ue.EditorAssetLibrary
graph=ue.MaterialEditingLibrary
dest='/Game/RidgeRide/Maps/Alpes/Field/Traverse'
path=dest+'/'+name
tex=lib.load_asset(folder+'/J01/J01Mat_BaseColor')
if not tex:
    raise RuntimeError('Missing J01 atlas')
if lib.does_asset_exist(path):
    mat=lib.load_asset(path)
    graph.delete_all_material_expressions(mat)
else:
    mat=ue.AssetToolsHelpers.get_asset_tools().create_asset(name,dest,ue.Material,ue.MaterialFactoryNew())
mat.set_editor_property('two_sided',True)
mat.set_editor_property('used_with_instanced_static_meshes',True)
mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_MASKED)
mat.set_editor_property('opacity_mask_clip_value',.51)
sample=graph.create_material_expression(mat,ue.MaterialExpressionTextureSample,-700,-280)
sample.set_editor_property('texture',tex)
assert graph.connect_material_property(sample,'A',ue.MaterialProperty.MP_OPACITY_MASK)
# Reduce the direct term on clear slopes and retain a small diffuse floor
# through deep canopy shadow without lifting the entire forest exposure.
for pin,k,y in [(ue.MaterialProperty.MP_BASE_COLOR,.80,-360),(ue.MaterialProperty.MP_EMISSIVE_COLOR,.11,-160)]:
    term=graph.create_material_expression(mat,ue.MaterialExpressionMultiply,-330,y)
    term.set_editor_property('const_b',k)
    assert graph.connect_material_expressions(sample,'RGB',term,'A')
    assert graph.connect_material_property(term,'',pin)
for pin,k,y in [(ue.MaterialProperty.MP_ROUGHNESS,.92,80),(ue.MaterialProperty.MP_SPECULAR,.10,230)]:
    value=graph.create_material_expression(mat,ue.MaterialExpressionConstant,-310,y)
    value.set_editor_property('r',k)
    assert graph.connect_material_property(value,'',pin)
graph.recompile_material(mat)
if not lib.save_loaded_asset(mat,only_if_is_dirty=False):
    raise RuntimeError('Failed to save grass material')
ue.log('Alpes grass material ready')
