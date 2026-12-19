"""Import the reviewed Alpes V01 set. Run with UnrealEditor-Cmd and PythonScriptPlugin."""
from pathlib import Path
import unreal as ue

project=Path(ue.Paths.project_dir()).resolve()
work=project/'Assets/Environment/Work'
folder='/Game/RidgeRide/Environment/Field'
lib=ue.EditorAssetLibrary
editor=ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
manager=ue.InterchangeManager.get_interchange_manager_scripted()

def race_material(mat):
    # Billboard cutouts must survive the switch to the far crown atlas.
    # Keep the marker colours readable when the camera faces the sun.
    graph=ue.MaterialEditingLibrary
    name=mat.get_name()
    if name=='M_K04':
        tex=lib.load_asset(folder+'/K04/T_K04_BaseColor')
        if not tex: raise RuntimeError('Missing talus colour texture')
        graph.delete_all_material_expressions(mat)
        chip=graph.create_material_expression(mat,ue.MaterialExpressionTextureSample,-710,-370)
        chip.set_editor_property('texture',tex)
        grey=graph.create_material_expression(mat,ue.MaterialExpressionMultiply,-320,-370)
        grey.set_editor_property('const_b',.30)
        assert graph.connect_material_expressions(chip,'RGB',grey,'A')
        assert graph.connect_material_property(grey,'',ue.MaterialProperty.MP_BASE_COLOR)
        for pin,amount,y in [(ue.MaterialProperty.MP_ROUGHNESS,.92,100),(ue.MaterialProperty.MP_SPECULAR,.13,240)]:
            const=graph.create_material_expression(mat,ue.MaterialExpressionConstant,-310,y)
            const.set_editor_property('r',amount)
            assert graph.connect_material_property(const,'',pin)
        return
    leaves=name in ('Sprays','Crown','Meadow','Fern','H03Tree','H04Tree','J01Mat','J02Mat','J03Mat','K01Tree','K02Tree','K03Brush')
    village=name in ('M_H01','M_H02','M_H06')
    if not leaves and not village and name not in ('Ribbon','Marker','Waymark'): return
    path=mat.get_path_name().split('.')[0]+'_BaseColor'
    if village: path=path.replace('/M_H','/T_H')
    tex=lib.load_asset(path)
    if not tex: raise RuntimeError(path)
    graph.delete_all_material_expressions(mat)
    if leaves:
        mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_MASKED)
        # Maintain leaf coverage as distant masked cards switch mips.
        clip=.46 if name.startswith('J') else .49 if name in ('H03Tree','H04Tree') else .34
        if name.startswith('K'): clip=.44 if name=='K03Brush' else .47
        mat.set_editor_property('opacity_mask_clip_value',clip)
    elif name!='Waymark' and not village:
        mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_OPAQUE)
        normal=graph.create_material_expression(mat,ue.MaterialExpressionTextureSample,-720,0)
        normal.set_editor_property('texture',lib.load_asset(path.replace('_BaseColor','_Normal')))
        normal.set_editor_property('sampler_type',ue.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        assert graph.connect_material_property(normal,'RGB',ue.MaterialProperty.MP_NORMAL)
        orm=graph.create_material_expression(mat,ue.MaterialExpressionTextureSample,-720,360)
        mask=lib.load_asset(path.replace('_BaseColor','_ORM'))
        mask.set_editor_property('srgb',False)
        mask.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_MASKS)
        lib.save_loaded_asset(mask,only_if_is_dirty=False)
        orm.set_editor_property('texture',mask)
        orm.set_editor_property('sampler_type',ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
        assert graph.connect_material_property(orm,'R',ue.MaterialProperty.MP_AMBIENT_OCCLUSION)
        assert graph.connect_material_property(orm,'G',ue.MaterialProperty.MP_ROUGHNESS)
        assert graph.connect_material_property(orm,'B',ue.MaterialProperty.MP_METALLIC)
    sample=graph.create_material_expression(mat,ue.MaterialExpressionTextureSample,-720,-440)
    sample.set_editor_property('texture',tex)
    assert graph.connect_material_property(sample,'RGB',ue.MaterialProperty.MP_BASE_COLOR)
    if leaves:
        assert graph.connect_material_property(sample,'A',ue.MaterialProperty.MP_OPACITY_MASK)
    fill=graph.create_material_expression(mat,ue.MaterialExpressionMultiply,-330,-440)
    fill.set_editor_property('const_b',.43 if village else .038 if leaves else .60 if name=='Waymark' else .85)
    if name.startswith('J'): fill.set_editor_property('const_b',0. if name=='J03Mat' else .02)
    if leaves:
        spec=graph.create_material_expression(mat,ue.MaterialExpressionConstant,-350,240)
        spec.set_editor_property('r',.15)
        assert graph.connect_material_property(spec,'',ue.MaterialProperty.MP_SPECULAR)
    if village or leaves:
        rough=graph.create_material_expression(mat,ue.MaterialExpressionConstant,-350,140)
        rough.set_editor_property('r',.90 if leaves else .82)
        assert graph.connect_material_property(rough,'',ue.MaterialProperty.MP_ROUGHNESS)
    assert graph.connect_material_expressions(sample,'RGB',fill,'A')
    assert graph.connect_material_property(fill,'',ue.MaterialProperty.MP_EMISSIVE_COLOR)

def model(src,dest,name):
    path=dest+'/'+name
    if not lib.does_asset_exist(path):
        pipe=ue.InterchangeGenericAssetsPipeline()
        pipe.set_editor_property('asset_name',name)
        pipe.set_editor_property('use_source_name_for_asset',True)
        mesh=pipe.get_editor_property('mesh_pipeline')
        mesh.set_editor_property('combine_static_meshes_behavior',ue.InterchangeCombineStaticMeshesBehavior.ALL)
        mesh.set_editor_property('import_skeletal_meshes',False)
        mesh.set_editor_property('collision',False)
        args=ue.ImportAssetParameters()
        args.set_editor_property('is_automated',True)
        args.set_editor_property('destination_name',name)
        args.set_editor_property('override_pipelines',[ue.SoftObjectPath(pipe.get_path_name())])
        if not manager.import_asset(dest,manager.create_source_data(str(src)),args):
            raise RuntimeError(str(src))
        lib.save_directory(dest,only_if_is_dirty=False)
    item=lib.load_asset(path)
    if not isinstance(item,ue.StaticMesh):
        raise RuntimeError(path)
    ue.log(f'Alpes import {name} {item.get_bounding_box()} slots={item.get_num_sections(0)}')
    return item

detail=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'DetailImport')
ids=['G01','G02','G03','G04','G06'] if detail else ['A01','A02','B01','C01','C02','D01','D02']
vista=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'VistaImport')
if vista: ids=['H01','H02','H03','H04','H06']
summit=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'SummitImport')
if summit: ids=['B01','G03','G04','H03','H04']+[f'J{i:02}' for i in range(1,12)]
if ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'LiftImport'):
    summit=True
    ids=['J10','J11']
if ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'ReliefImport'):
    ids=['K01','K02','K03','K04','K07','K08','K09']
    summit=True
for ident in ids:
    srcs=sorted((work/ident/'V01/Export').glob('*.glb'))
    if not srcs: raise RuntimeError(f'Missing export for {ident}')
    name='SM_'+ident
    asset=model(srcs[0],folder+'/'+ident,name)
    # Use the art team's supplied distant meshes, retaining the near material slots.
    for i,src in enumerate(srcs[1:],1):
        if editor.get_lod_count(asset)>i: continue
        dest=folder+'/B01/Far' if i==3 else '/Game/Developers/AlpesImport/'+ident+'L'+str(i)
        lod=model(src,dest,name+'L'+str(i))
        if editor.set_lod_from_static_mesh(asset,i,lod,0,True)!=i:
            raise RuntimeError(str(src))
    tree=ident=='B01'
    slots=list(asset.get_editor_property('static_materials'))[:asset.get_num_sections(0)]
    if tree:
        far=lib.load_asset(folder+'/B01/Far/SM_B01L3')
        slots.append(far.get_editor_property('static_materials')[0])
    for level in range(1,len(srcs)):
        for section in range(asset.get_num_sections(level)):
            slot=2 if tree and (level==3 or (level==2 and section==1)) else section
            editor.set_lod_material_slot(asset,slot,level,section)
    asset.set_editor_property('static_materials',slots)
    for slot in slots:
        mat=slot.get_editor_property('material_interface')
        if not isinstance(mat,ue.Material):
            raise RuntimeError(f'Expected a material, got {mat}')
        mat.set_editor_property('used_with_instanced_static_meshes',True)
        if mat.get_name() in ('Sprays','Crown','Ribbon','Meadow','Fern','H03Tree','H04Tree','J01Mat','J02Mat','J03Mat','K01Tree','K02Tree','K03Brush'):
            mat.set_editor_property('two_sided',True)
        race_material(mat)
        ue.MaterialEditingLibrary.recompile_material(mat)
        lib.save_loaded_asset(mat,only_if_is_dirty=False)
        ue.log(f'Alpes usage {mat.get_path_name()} {mat.get_editor_property("used_with_instanced_static_meshes")}')
    for level in range(len(srcs)):
        indices=[editor.get_lod_material_slot(asset,level,s) for s in range(asset.get_num_sections(level))]
        ue.log(f'Alpes sections {ident} L{level} {indices}')
        assert all(0<=idx<len(slots) for idx in indices)
    if vista or summit:
        if len(srcs)==2: editor.set_lod_screen_sizes(asset,[1.,.158])
    elif not detail: editor.set_lod_screen_sizes(asset,[1.,.38,.15,.058] if tree else [1.,.14,.047])
    lib.save_loaded_asset(asset,only_if_is_dirty=False)
    ue.log(f'Alpes ready {name} lods={editor.get_lod_count(asset)} slots={len(asset.get_editor_property("static_materials"))}')
