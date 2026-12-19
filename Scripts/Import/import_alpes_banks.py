"""Import and place fitted road margins. Run after the Banks terrain import."""
import json
import struct
from pathlib import Path
import unreal as ue
import runpy

surface_path = runpy.run_path(str(Path(ue.Paths.project_dir()).resolve() / "Scripts/Import/environment_paths.py"))["surface_path"]

cutbank=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'CutbankImport')
stage=Path(ue.Paths.project_dir()).resolve()/'Saved/Temp'/('AlpesCutbank' if cutbank else 'AlpesBanks')
segments=json.loads((stage/'banks.json').read_text(encoding='utf8'))
base='/Game/RidgeRide/Maps/Alpes/Field/Traverse'
folder=base+('/Cutbank' if cutbank else '/Banks')
lib=ue.EditorAssetLibrary
graph=ue.MaterialEditingLibrary
editor=ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
prefix='Cut bank '


def save(asset):
    for _ in range(3):
        if lib.save_loaded_asset(asset,only_if_is_dirty=False):
            return
    raise RuntimeError(asset.get_path_name())


def material(forest):
    name='M_BankForest' if forest else 'M_BankMeadow'
    path=folder+'/'+name
    mat=lib.load_asset(path) if lib.does_asset_exist(path) else ue.AssetToolsHelpers.get_asset_tools().create_asset(name,folder,ue.Material,ue.MaterialFactoryNew())
    graph.delete_all_material_expressions(mat)
    if cutbank:
        # The profile already intersects the ground at both ends. Alpha
        # clipping removes thin soil and can punch holes through the lip.
        mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_OPAQUE)
        mat.set_editor_property('two_sided',True)
    else:
        mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_MASKED)
        mat.set_editor_property('opacity_mask_clip_value',.31)
    graph.set_material_usage(mat,ue.MaterialUsage.MATUSAGE_NANITE)

    def node(kind,x,y,**props):
        item=graph.create_material_expression(mat,getattr(ue,'MaterialExpression'+kind),x,y)
        for attr,val in props.items():
            item.set_editor_property(attr,val)
        return item

    def link(a,b,pin,ch=''):
        if not graph.connect_material_expressions(a,ch,b,pin):
            raise RuntimeError(name+pin)

    def out(a,pin):
        if not graph.connect_material_property(a,'',getattr(ue.MaterialProperty,'MP_'+pin)):
            raise RuntimeError(name+pin)

    def op(kind,a,b,x,y):
        p=node(kind,x,y)
        link(a,p,'A')
        if isinstance(b,float):
            p.set_editor_property('const_b',b)
        else:
            link(b,p,'B')
        return p

    def mul(a,b,x,y):
        return op('Multiply',a,b,x,y)

    def add(a,b,x,y):
        return op('Add',a,b,x,y)

    def mix(a,b,t,x,y):
        item=op('LinearInterpolate',a,b,x,y)
        link(t,item,'Alpha')
        return item

    def channel(a,c,x,y):
        item=node('ComponentMask',x,y,r=c=='R',g=c=='G',b=c=='B',a=False)
        link(a,item,'')
        return item

    def sat(a,x,y):
        item=node('Saturate',x,y)
        link(a,item,'')
        return item

    def sample(part,kind,y):
        tex=lib.load_asset(surface_path(base+'/T_'+part+'_'+kind))
        if not tex:
            raise RuntimeError(part+kind)
        sampler=dict(Normal='NORMAL',BaseColor='COLOR',Masks='MASKS')[kind]
        return node('TextureSample',-3500,y,texture=tex,sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,
                    sampler_type=getattr(ue.MaterialSamplerType,'SAMPLERTYPE_'+sampler))

    # UV0 follows the terrain basis. UV1 is the exposed cut to root mat
    # transition, plus the same patch field that determines plant density.
    shape=node('TextureCoordinate',-3690,-710,coordinate_index=1)
    edge=channel(shape,'R',-3340,-775)
    life=channel(shape,'G',-3340,-580)
    masks=sample('Humus','Masks',-1280)
    micro=add(channel(masks,'R',-3120,-1300),-.5,-2920,-1300)
    moss=channel(masks,'G',-3120,-1130)
    # The outer centimetres of the cut break into separate clods. Let the
    # underlying forest floor show through, avoiding a clean mesh seam.
    rim=node('TextureCoordinate',-3290,-2020,coordinate_index=2)
    relief=channel(rim,'R',-2920,-1960)
    apron=channel(rim,'G',-2920,-1740)
    fissure=sample('Fissure','Masks',-2600)
    grains=channel(fissure,'G',-2940,-2440)
    crumb=add(mul(micro,1.18,-2470,-1810),mul(add(grains,-.5,-2530,-2270),1.26,-2260,-2290),-1910,-2120)
    if cutbank:
        # The outer root plate interrupts a mineral face, with dark damp
        # soil concentrated just below the turf rather than at the toe.
        top=sat(add(edge,mul(crumb,.32,-1960,-1300),-1740,-1170),-1520,-1170)
        face=mul(top,add(mul(top,-1.,-1320,-1410),1.,-1090,-1410),-850,-1350)
        band=mul(mul(face,4.,-620,-1350),add(mul(relief,.75,-840,-1660),.25,-610,-1660),-360,-1400)
        turf=sat(add(mul(top,2.45,-1300,-930),-1.39,-1070,-930),-830,-930)
        rooted=mul(turf,sat(add(mul(life,.69 if forest else .91,-1670,-500),
                                 mul(moss,.55,-1640,-740),-1340,-610),-1090,-610),-610,-690)
        # Raised grains in the existing fissure atlas correspond to clasts.
        # Threshold the coarse fraction and soften the transition at the toes.
        chips=channel(fissure,'B',-2920,-2730)
        mineral=add(mul(chips,4.9,-2600,-2690),mul(grains,1.65,-2600,-2900),-2330,-2700)
        gravel=sat(add(mineral,-3.80,-2100,-2700),-1850,-2700)
        gravel=mul(gravel,add(mul(top,-.73,-1670,-2500),.87,-1420,-2520),-1190,-2640)
        layers=sat(add(mul(top,1.63,-1610,-330),-.24,-1360,-330),-1120,-330)
        uv=node('TextureCoordinate',-4300,1900,coordinate_index=0)
        chips_uv=mul(uv,1.51,-4010,1900)
        for kind,y in [('BaseColor',0),('Normal',2470)]:
            loam=sample('Loam',kind,y+40)
            humus=sample('Humus',kind,y+500)
            needles=sample('Duff',kind,y+970)
            grass=sample('Sward',kind,y+1440)
            stone=sample('Shale',kind,y+1910)
            link(chips_uv,stone,'UVs')
            if kind=='BaseColor':
                loam=mul(loam,node('Constant3Vector',-3220,240,constant=ue.LinearColor(.51,.52,.50,1.)),-2940,80)
                tint=(.78,.86,.56) if forest else (1.18,1.25,.68)
                grass=mul(grass,node('Constant3Vector',-3200,1670,constant=ue.LinearColor(*tint,1.)),-2870,1430)
            soil=mix(loam,humus,layers,-2250,y+340)
            roots=mix(soil,needles,mul(band,.53,-2160,y+730),-1830,y+530)
            cap=mix(roots,grass,rooted,-1480,y+810)
            coat=mix(cap,stone,gravel,-1160,y+1020)
            if kind=='Normal':
                norm=node('Normalize',-750,y+1020)
                link(coat,norm,'')
                out(norm,'NORMAL')
            else:
                tonal=add(mul(sat(add(crumb,.5,-1360,60),-1110,60),.61,-870,60),.71,-610,60)
                strata=add(add(mul(band,-.36,-900,320),mul(apron,.11,-890,530),-650,340),.97,-410,350)
                diffuse=mul(coat,mul(tonal,strata,-140,420),100,730)
                out(diffuse,'BASE_COLOR')
                out(mul(diffuse,.084 if forest else .032,360,1010),'EMISSIVE_COLOR')
        damp=add(mul(band,-.14,-2140,4910),.81,-1910,4910)
        out(mix(damp,channel(masks,'B',-1920,5200),turf,-1660,5000),'ROUGHNESS')
        out(node('Constant',-1240,5220,r=.21),'SPECULAR')
        graph.recompile_material(mat)
        save(mat)
        return mat
    out(add(relief,mul(crumb,.66,-1650,-2000),-1430,-1800),'OPACITY_MASK')
    rootmat=sat(add(edge,mul(micro,.74,-2650,-1230),-2400,-920),-2140,-920)
    leaf=sat(add(mul(life,.65 if forest else .95,-2780,-480),mul(moss,.63,-2730,-680),-2380,-550),-2120,-550)
    leaf=mul(rootmat,leaf,-1780,-560)
    for kind,y in [('BaseColor',100),('Normal',1660)]:
        humus=sample('Humus',kind,y)
        loam=sample('Loam',kind,y+455)
        grass=sample('Sward',kind,y+881)
        if kind=='BaseColor':
            loam=mul(loam,node('Constant3Vector',-3100,815,constant=ue.LinearColor(.40,.36,.32,1.)),-2850,575)
            tint=(.96,.63,.27) if forest else (1.61,1.14,.46)
            grass=mul(grass,node('Constant3Vector',-3100,1310,constant=ue.LinearColor(*tint,1.)),-2730,1110)
        bank=mix(loam,humus,rootmat,-1510,y+160)
        result=mix(bank,grass,leaf,-1150,y+50)
        if kind=='Normal':
            norm=node('Normalize',-640,y)
            link(result,norm,'')
            out(norm,'NORMAL')
        else:
            value=add(mul(crumb,.56,-1070,-490),.93,-805,-485)
            diffuse=mul(result,mul(value,add(mul(apron,.26,-1070,-290),.74,-830,-260),-610,-410),-410,200)
            out(diffuse,'BASE_COLOR')
            out(mul(diffuse,.052 if forest else .02,-310,580),'EMISSIVE_COLOR')
    out(mix(node('Constant',-1550,3090,r=.68),channel(masks,'B',-1530,3340),rootmat,-1030,3300),'ROUGHNESS')
    out(node('Constant',-920,3650,r=.21),'SPECULAR')
    graph.recompile_material(mat)
    save(mat)
    return mat


def check_bounds(name,mesh):
    # Verify Interchange's (X,Z,Y) axis conversion before adding the
    # centimetre origin. Large chunks can hide a flipped Y axis otherwise.
    with (stage/(name+'.glb')).open('rb') as source:
        header=source.read(20)
        doc=json.loads(source.read(struct.unpack_from('<I',header,12)[0]))
    position=doc['meshes'][0]['primitives'][0]['attributes']['POSITION']
    bounds=mesh.get_bounding_box()
    for side in ('min','max'):
        x,y,z=doc['accessors'][position][side]
        expected=ue.Vector(x*100.,z*100.,y*100.)
        if (getattr(bounds,side)-expected).length()>2.:
            raise RuntimeError(f'{name} {side} bounds {bounds} expected {expected}')


def install(seg,mat,material_only):
    name=seg['name']
    path=folder+'/'+name
    if material_only:
        mesh=lib.load_asset(path)
    else:
        pipe=ue.InterchangeGenericAssetsPipeline()
        pipe.set_editor_property('asset_name',name)
        pipe.set_editor_property('use_source_name_for_asset',True)
        mp=pipe.get_editor_property('mesh_pipeline')
        for prop,value in dict(combine_static_meshes_behavior=ue.InterchangeCombineStaticMeshesBehavior.ALL,
                               import_skeletal_meshes=False,collision=False,generate_lightmap_u_vs=False,build_nanite=True).items():
            mp.set_editor_property(prop,value)
        pipe.get_editor_property('material_pipeline').set_editor_property('import_materials',False)
        args=ue.ImportAssetParameters()
        args.set_editor_property('is_automated',True)
        args.set_editor_property('replace_existing',True)
        args.set_editor_property('destination_name',name)
        args.set_editor_property('override_pipelines',[ue.SoftObjectPath(pipe.get_path_name())])
        manager=ue.InterchangeManager.get_interchange_manager_scripted()
        source=manager.create_source_data(str(stage/(name+'.glb')))
        if not manager.import_asset(folder,source,args):
            raise RuntimeError(name)
        mesh=lib.load_asset(path)
    if not mesh or editor.get_num_uv_channels(mesh,0)<3 or mesh.get_num_sections(0)!=1:
        raise RuntimeError('Missing bank channel '+name)
    if cutbank:
        check_bounds(name,mesh)
    mesh.set_material(0,mat)
    save(mesh)
    ue.log(f'Alpes bank ready {name} {seg["triangles"]} triangles {mesh.get_bounding_box()}')


def place(actors):
    for actor in actors.get_all_level_actors():
        if actor.get_actor_label().startswith(prefix+'SM_Bank'):
            if not actors.destroy_actor(actor):
                raise RuntimeError(actor.get_actor_label())
    for seg in segments:
        actor=actors.spawn_actor_from_class(ue.StaticMeshActor,ue.Vector(*seg['origin']))
        actor.set_actor_label(prefix+seg['name'])
        actor.modify()
        actor.set_actor_enable_collision(False)
        comp=actor.get_component_by_class(ue.StaticMeshComponent)
        comp.modify()
        comp.set_static_mesh(lib.load_asset(folder+'/'+seg['name']))
        comp.set_collision_profile_name('NoCollision')
        comp.set_collision_enabled(ue.CollisionEnabled.NO_COLLISION)
        # The longest fitted mesh spans more than 300 m. A fixed 155 m
        # centre-distance cull can hide the near end directly under the bike.
        comp.set_editor_property('ld_max_draw_distance',0. if cutbank else 15500.)
    verify(actors)


def verify(actors):
    scene={a.get_actor_label():a for a in actors.get_all_level_actors()}
    for seg in segments:
        actor=scene[prefix+seg['name']]
        comp=actor.get_component_by_class(ue.StaticMeshComponent)
        if (actor.get_actor_location()-ue.Vector(*seg['origin'])).length()>.05 or comp.get_collision_enabled()!=ue.CollisionEnabled.NO_COLLISION:
            raise RuntimeError(f"{seg['name']} at {actor.get_actor_location()} wanted {seg['origin']} collision {comp.get_collision_enabled()}")
        if comp.get_editor_property('static_mesh').get_name()!=seg['name'] or not comp.get_material(0).get_name().startswith('M_Bank'):
            raise RuntimeError('Invalid bank '+seg['name'])
        if cutbank:
            mesh=comp.get_editor_property('static_mesh')
            material_name='M_BankForest' if seg['forest'] else 'M_BankMeadow'
            if mesh!=lib.load_asset(folder+'/'+seg['name']) or comp.get_material(0)!=lib.load_asset(folder+'/'+material_name):
                raise RuntimeError('Wrong bank revision '+seg['name'])
            if not comp.is_visible() or comp.get_editor_property('ld_max_draw_distance')!=0.:
                raise RuntimeError('Hidden or distance-culled bank '+seg['name'])
    ue.log('Alpes banks verified '+str(len(segments)))


if __name__=='__main__':
    if not lib.does_directory_exist(folder):
        lib.make_directory(folder)
    mats=[material(False),material(True)]
    for seg in segments:
        install(seg,mats[int(seg['forest'])],ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'BankMaterialsOnly'))
