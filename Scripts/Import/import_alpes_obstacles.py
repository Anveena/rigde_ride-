"""Apply Alpes obstacle surface treatments to existing instances and their LODs."""
from pathlib import Path
import unreal as ue
import runpy

surface_path = runpy.run_path(str(Path(ue.Paths.project_dir()).resolve() / "Scripts/Import/environment_paths.py"))["surface_path"]

field = '/Game/RidgeRide/Environment/Field/'
src = Path(ue.Paths.project_dir()).resolve()/'Assets/Environment/Work'
graph = ue.MaterialEditingLibrary
lib = ue.EditorAssetLibrary
materials = {
    'A01': ('Bark','Break'), 'A02': ('Bark','Loam'),
    'C01': ('Serac',), 'C02': ('Serac',),
    'D01': ('Ribbon',), 'D02': ('Marker',), 'G06': ('Waymark',),
    **{k: ('M_'+k,) for k in ('G01','G02','J09','K04')}
}


def load(path):
    item = lib.load_asset(surface_path(path))
    if not item:
        raise RuntimeError('Missing '+path)
    return item


def save(item):
    for _ in range(3):
        if lib.save_loaded_asset(item,only_if_is_dirty=False):
            return
    raise RuntimeError('Cannot save '+item.get_path_name())


def surface(key, name):
    folder = field+key+'/'
    mat = load(folder+name)
    path = src/key/'V02/Textures'/f'T_{key}_{name}_Weather.png'
    if not path.is_file():
        raise FileNotFoundError(path)
    job = ue.AssetImportTask()
    for k,v in dict(filename=str(path),destination_path=field+key,replace_existing=True,
                    automated=True,save=False).items():
        job.set_editor_property(k,v)
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([job])
    if not job.get_objects():
        raise RuntimeError('Texture import failed '+str(path))
    tex = load(folder+path.stem)
    tex.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_DEFAULT)
    tex.set_editor_property('srgb',True)
    save(tex)
    graph.delete_all_material_expressions(mat)
    mat.set_editor_property('used_with_instanced_static_meshes',True)
    mat.set_editor_property('two_sided',key=='D01')
    mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_OPAQUE)

    def node(cls,x,y,**props):
        obj = graph.create_material_expression(mat,getattr(ue,'MaterialExpression'+cls),x,y)
        for k,v in props.items():
            obj.set_editor_property(k,v)
        return obj

    def link(a,b,pin,channel=''):
        if not graph.connect_material_expressions(a,channel,b,pin):
            raise RuntimeError(f'{key}/{name} {pin}')

    def out(a,prop,channel=''):
        if not graph.connect_material_property(a,channel,getattr(ue.MaterialProperty,'MP_'+prop)):
            raise RuntimeError(f'{key}/{name} {prop}')

    def op(cls,a,b,x,y,channel=''):
        p = node(cls,x,y)
        link(a,p,'A',channel)
        if isinstance(b,float):
            p.set_editor_property('const_b',b)
        else:
            link(b,p,'B')
        return p

    def sample(texture,x,y):
        mode = texture.get_editor_property('compression_settings')
        if mode==ue.TextureCompressionSettings.TC_NORMALMAP:
            sampler = ue.MaterialSamplerType.SAMPLERTYPE_NORMAL
        elif mode==ue.TextureCompressionSettings.TC_MASKS:
            sampler = ue.MaterialSamplerType.SAMPLERTYPE_MASKS
        elif texture.get_editor_property('srgb'):
            sampler = ue.MaterialSamplerType.SAMPLERTYPE_COLOR
        else:
            sampler = ue.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR
        return node('TextureSample',x,y,texture=texture,sampler_type=sampler,
                    sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)

    colour = sample(tex,-1740,-660)
    ice = name=='Serac'
    signal = key in ('D01','D02','G06')
    # Preserve original sculpted normals and crevice occlusion. Roughness lives
    # in the alpha channel of the colour map, unaffected by sRGB conversion.
    if key not in ('K04','G06'):
        stem = folder+('T_'+key if name.startswith('M_') else name)
        normal = load(stem+'_Normal')
        orm = load(stem+'_ORM')
        if normal.get_editor_property('compression_settings')!=ue.TextureCompressionSettings.TC_NORMALMAP:
            normal.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_NORMALMAP)
            normal.set_editor_property('srgb',False)
            save(normal)
        if orm.get_editor_property('srgb'):
            orm.set_editor_property('srgb',False)
            orm.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_MASKS)
            save(orm)
        out(sample(normal,-570,1080),'NORMAL')
        out(sample(orm,-570,660),'AMBIENT_OCCLUSION','R')
    out(colour,'ROUGHNESS','A')
    gain,spread = {'K04':(.29,.22),'G01':(.59,.34),'G02':(.50,.26),'J09':(.58,.26)}.get(
        key,(.93,.07) if signal else (.78,.24) if ice else (.83,.35))
    seed = node('PerInstanceRandom',-1740,-1050)
    level = op('Add',op('Multiply',seed,spread,-1510,-1040),gain,-1300,-1040)
    diffuse = op('Multiply',colour,level,-1100,-690,'RGB')
    if ice or name.startswith('M_') or name in ('Bark','Loam'):
        # Oblique world projection varies details across scaled instances,
        # preserving the original tangent frame. Frost settles on ledges.
        position = node('WorldPosition',-2580,10)
        plane = node('ComponentMask',-2330,10,r=True,g=True,b=False,a=False)
        height = node('ComponentMask',-2330,260,r=False,g=False,b=True,a=False)
        link(position,plane,'')
        link(position,height,'')
        incline = node('Constant2Vector',-2310,480,r=.78,g=1.47)
        projection = op('Add',plane,op('Multiply',height,incline,-2060,270),-1840,80)
        atlas = 'Firn' if ice else 'Duff' if name in ('Bark','Loam') else 'Shale'
        detail = sample(load('/Game/RidgeRide/Maps/Alpes/Field/Traverse/T_'+atlas+'_BaseColor'),-1390,80)
        uv = op('Multiply',projection,1./(495. if key=='J09' else 193.),-1620,80)
        link(uv,detail,'UVs')
        if ice:
            up = node('ComponentMask',-1380,-1400,r=False,g=False,b=True,a=False)
            link(node('PixelNormalWS',-1620,-1400),up,'')
            level = op('Add',op('Multiply',up,1.16,-1170,-1400),-.56,-950,-1400)
            cap = node('Saturate',-740,-1400)
            link(level,cap,'')
            mix = op('LinearInterpolate',diffuse,detail,-490,-580)
            link(cap,mix,'Alpha')
            diffuse = mix
        else:
            modulation = op('Add',op('Multiply',detail,1.54,-1080,120,'G'),.80,-850,120)
            diffuse = op('Multiply',diffuse,modulation,-590,-560)
    out(diffuse,'BASE_COLOR')
    out(node('Constant',-260,400,r=.36 if ice else .29 if signal else .18),'SPECULAR')
    fill = .15 if signal else .041 if key in ('A01','A02') else .015
    out(op('Multiply',diffuse,fill,-275,-90),'EMISSIVE_COLOR')
    graph.recompile_material(mat)
    save(mat)
    ue.log(f'Alpes obstacle {key}/{name} ready')


if __name__=='__main__':
    cmd = ue.SystemLibrary.get_command_line()
    chosen = [k for k in materials if ue.SystemLibrary.parse_param(cmd,'Look'+k)]
    for ident in chosen or materials:
        for material in materials[ident]:
            surface(ident,material)
    ue.log('Alpes obstacle import complete '+','.join(chosen or materials))
