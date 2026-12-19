"""Import two authored levels per N mesh, using the existing forest GLB pipeline."""
from pathlib import Path
import runpy
import unreal as ue

root=Path(ue.Paths.project_dir()).resolve()
helpers=runpy.run_path(str(root/'Scripts/Import/import_alpes_forest.py'))
field=helpers['field']
editor=helpers['editor']
lib=ue.EditorAssetLibrary
tools=ue.AssetToolsHelpers.get_asset_tools()
graph=ue.MaterialEditingLibrary
keys='N01 N02 N03 N11 N12 N13 N14 N15 N21 N22 N23 N24 N25'.split()


def save(obj):
    for _ in range(3):
        if lib.save_loaded_asset(obj,only_if_is_dirty=False):
            return
    raise RuntimeError(obj.get_path_name())


def material(key,folder,albedo,glade=False):
    stone=key.startswith('N2')
    name=('M_Glade_' if glade else 'M_')+key
    path=folder+'/'+name
    mat=lib.load_asset(path) if lib.does_asset_exist(path) else tools.create_asset(name,folder,ue.Material,ue.MaterialFactoryNew())
    graph.delete_all_material_expressions(mat)
    mat.set_editor_property('used_with_instanced_static_meshes',True)
    mat.set_editor_property('two_sided',not stone)
    if not stone:
        mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_MASKED)
        mat.set_editor_property('opacity_mask_clip_value',.37)
        if key not in ('N03','N15','N33','N34'):
            mat.set_editor_property('shading_model',ue.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)

    def node(kind,x,y,**props):
        item=graph.create_material_expression(mat,getattr(ue,'MaterialExpression'+kind),x,y)
        for attr,val in props.items():
            item.set_editor_property(attr,val)
        return item

    def link(a,b,pin,channel=''):
        if not graph.connect_material_expressions(a,channel,b,pin):
            raise RuntimeError(f'{key} {pin}')

    def out(a,pin,channel=''):
        if not graph.connect_material_property(a,channel,getattr(ue.MaterialProperty,'MP_'+pin)):
            raise RuntimeError(f'{key} {pin}')

    def multiply(a,b,y):
        op=node('Multiply',-350,y)
        link(a,op,'A')
        if isinstance(b,float):
            op.set_editor_property('const_b',b)
        else:
            link(b,op,'B')
        return op

    tex=node('TextureSample',-1290,60,texture=albedo)
    tone=node('LinearInterpolate',-840,-450)
    # Exposed rocks receive direct sun. Match the weathered matrix under
    # the same illumination, leaving a lighter edge on freshly split shale.
    palette={
        'N21':((.32,.38,.46),(.76,.74,.73)),
        'N22':((.43,.47,.52),(.78,.81,.91)),
        'N23':((.105,.15,.22),(.42,.50,.65)),
        'N24':((.34,.39,.48),(.82,.89,.98)),
        'N25':((.53,.57,.66),(.81,.87,.91)),
        'N13':((.57,.48,.47),(.98,.84,.66)),
        'N02':((.48,.58,.61),(.96,.89,.72)),
    }
    if glade:
        palette.update(N11=((.45,.61,.68),(.89,.90,.68)),
                       N13=((.44,.46,.54),(.88,.73,.57)),
                       N14=((.55,.68,.80),(1.12,.96,.78)))
    cool,warm=palette.get(key,((.70,.78,.84),(1.23,1.11,.91)))
    for pin,x,y,rgb in [('A',-1250,-650,cool),('B',-1250,-475,warm)]:
        link(node('Constant3Vector',x,y,constant=ue.LinearColor(*rgb,1.)),tone,pin)
    link(node('PerInstanceRandom',-1240,-243),tone,'Alpha')
    colour=multiply(tex,tone,-340)
    if glade:
        # Break up the perimeter of the grass with short, coherent variations
        # across the atlas cards. One continuous sample for both LODs.
        pos=node('ComponentMask',-1970,1150,r=True,g=True,b=False,a=False)
        link(node('WorldPosition',-2210,1150),pos,'')
        grid=node('Multiply',-1770,1150,const_b=1./610.)
        link(pos,grid,'A')
        noise=node('TextureSample',-1550,1150,texture=lib.load_asset('/Game/RidgeRide/Environment/Materials/Surface/T_Weather_Masks'),
                   sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,
                   sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
        link(grid,noise,'UVs')
        factor=node('Multiply',-1250,1220,const_b=.66)
        link(noise,factor,'A','B')
        light=node('Add',-990,1220,const_b=.63)
        link(factor,light,'A')
        colour=multiply(colour,light,-95)
    out(colour,'BASE_COLOR')
    if stone:
        for i,label in enumerate(('ORM','Normal')):
            stem='T_'+key+'_'+label
            job=ue.AssetImportTask()
            source=root/'Assets/Environment/Work'/key/'V01/Textures'/(stem+'.png')
            for prop,val in dict(filename=str(source),destination_path=folder,replace_existing=True,
                                 automated=True,save=False).items():
                job.set_editor_property(prop,val)
            tools.import_asset_tasks([job])
            img=lib.load_asset(folder+'/'+stem)
            if not img or not job.get_objects():
                raise RuntimeError(source)
            img.set_editor_property('srgb',False)
            img.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_NORMALMAP if i else ue.TextureCompressionSettings.TC_MASKS)
            if i:
                img.set_editor_property('flip_green_channel',False)
            save(img)
            t=node('TextureSample',-690,210+i*520,texture=img,sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_NORMAL if i else ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
            if i:
                out(t,'NORMAL')
            else:
                for pin,ch in zip(('AMBIENT_OCCLUSION','ROUGHNESS','METALLIC'),'RGB'):
                    out(t,pin,ch)
    else:
        if glade and key=='N11':
            growth=node('Multiply',-1220,1540,const_b=1.48)
            link(noise,growth,'A','R')
            density=node('Add',-980,1540,const_b=.072)
            link(growth,density,'A')
            blades=node('Multiply',-690,1540)
            link(tex,blades,'A','A')
            link(density,blades,'B')
            out(blades,'OPACITY_MASK')
        else:
            out(tex,'OPACITY_MASK','A')
        out(node('Constant',-720,500,r=.83),'ROUGHNESS')
        if key not in ('N03','N15','N33','N34'):
            out(multiply(colour,.22,720),'SUBSURFACE_COLOR')
            # Sky fill for the sides of overlapping, strongly occluded cards.
            fill={'N11':.225,'N14':.136}.get(key,.056) if glade else .056
            out(multiply(colour,fill,980),'EMISSIVE_COLOR')
    out(node('Constant',-380,340,r=.24),'SPECULAR')
    graph.recompile_material(mat)
    save(mat)
    return mat


def build(key):
    files=sorted((root/'Assets/Environment/Work'/key/'V01/Export').glob('*.glb'))
    (png,near),(other,far)=map(helpers['read_glb'],files)
    if png!=other or far>=near:
        raise RuntimeError(key+' LOD mismatch')
    folder=field+'/'+key
    target=folder+'/SM_'+key
    if not lib.does_directory_exist(folder):
        lib.make_directory(folder)
    only_material=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'VariantsMaterialOnly')
    tex=lib.load_asset(folder+'/T_'+key+'_BaseColor') if only_material else helpers['atlas'](key,png,'BaseColor')
    mat=material(key,folder,tex)
    if only_material:
        return
    # Start from a known two-LOD asset, replacing both levels and its only slot.
    mesh=lib.load_asset(target) if lib.does_asset_exist(target) else lib.duplicate_asset(field+'/K01/SM_K01',target)
    mesh.set_material(0,mat)
    slots=list(mesh.get_editor_property('static_materials'))
    for level,file in enumerate(files):
        source=helpers['temporary_mesh'](file,key,level)
        source.set_material(0,mat)
        if editor.set_lod_from_static_mesh(mesh,level,source,0,True)!=level:
            raise RuntimeError(file)
        editor.set_lod_material_slot(mesh,0,level,0)
        settings=editor.get_lod_reduction_settings(mesh,level)
        settings.set_editor_property('percent_triangles',1.)
        settings.set_editor_property('percent_vertices',1.)
        editor.set_lod_reduction_settings(mesh,level,settings)
    mesh.set_editor_property('static_materials',slots)
    editor.set_lod_screen_sizes(mesh,[1.,.145 if key.startswith('N0') else .078])
    for i,expected in enumerate((near,far)):
        if not .97*expected<=mesh.get_num_triangles(i)<=expected or editor.get_lod_material_slot(mesh,i,0)!=0:
            raise RuntimeError(f'{key} LOD{i}: {mesh.get_num_triangles(i)} expected {expected}')
    save(mesh)
    ue.log(f'Alpes variant ready {key} {near}/{far} {mesh.get_bounding_box()}')


if __name__=='__main__':
    command=ue.SystemLibrary.get_command_line()
    if ue.SystemLibrary.parse_param(command,'BanksImport'):
        keys=['N31','N32','N33','N34']
    selected=[k for k in keys if ue.SystemLibrary.parse_param(command,'Look'+k)]
    for key in selected or keys:
        build(key)
