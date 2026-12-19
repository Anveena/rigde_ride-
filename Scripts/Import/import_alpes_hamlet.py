"""Rebuild chalet, village street and gondola materials from their V02 atlas sets."""
from pathlib import Path
import unreal as ue

ROOT=Path(ue.Paths.project_dir()).resolve()
FIELD='/Game/RidgeRide/Environment/Field'
LIB=ue.EditorAssetLibrary
GRAPH=ue.MaterialEditingLibrary
KEYS=('H01','H02','H06','J04','J05','J06','J10','J11')


def save(asset):
    for _ in range(3):
        if LIB.save_loaded_asset(asset,only_if_is_dirty=False):
            return
    raise RuntimeError('Failed saving '+asset.get_path_name())


def outcrop_finish(key,node,link,output,base,norm,orm):
    """Independent finishes on the atlas islands defined in hamlet_finish.py."""
    def binary(op,a,b,x,y):
        p=node(op,x,y)
        link(a,p,'A')
        if isinstance(b,(int,float)):
            p.set_editor_property('const_b',float(b))
        else:
            link(b,p,'B')
        return p

    def unary(op,source,x,y,**args):
        p=node(op,x,y,**args)
        link(source,p,'')
        return p

    def mul(a,b,x,y):
        return binary('Multiply',a,b,x,y)

    def add(a,b,x,y):
        return binary('Add',a,b,x,y)

    def mix(a,b,weight,x,y):
        p=binary('LinearInterpolate',a,b,x,y)
        link(weight,p,'Alpha')
        return p

    def rgb(values,x,y):
        return node('Constant3Vector',x,y,constant=ue.LinearColor(*values,1.))

    # All chart UVs have padding. Quantizing the island rather than testing
    # the sampled albedo keeps small windows stable under mip changes.
    uv=node('TextureCoordinate',-5600,-260)
    barrier=key=='H06'
    cells=unary('Floor',mul(uv,2 if barrier else 4,-5360,-260),-5120,-260)
    row=unary('ComponentMask',cells,-4900,-50,r=False,g=True,b=False,a=False)
    if barrier:
        index=row
    else:
        column=unary('ComponentMask',cells,-4900,-330,r=True,g=False,b=False,a=False)
        index=add(mul(row,4,-4680,-50),column,-4440,-260)
    random=node('PerInstanceRandom',-4450,-620)
    colour=rgb((1.,1.,1.),-1720,-690)
    rough=node('ComponentMask',-1730,-430,r=False,g=True,b=False,a=False)
    link(orm,rough,'','RGB')

    # Each row specifies an inclusive island range, two linear reflectance
    # multipliers, and the extra roughness introduced by patina on that finish.
    if key in ('H01','H02','J04'):
        zones=[
            (0,0,(.66,.74,.78),(1.14,1.06,.90),.06),
            (1,1,(.68,.77,.84),(1.12,.95,.68),.08),
            (2,2,(.68,.51,.35),(1.22,1.22,1.25),.13),
            (3,3,(.51,.60,.71),(1.36,1.13,.97),.15),
            (4,5,(.61,.53,.43),(1.24,1.22,1.15),.11),
            (6,6,(.27,.64,.63),(1.58,.68,.42),.13),
            (8,9,(.49,.59,.69),(1.32,1.24,1.09),.09),
            (10,12,(.48,.52,.54),(1.46,1.06,.77),.14),
            (14,14,(.61,.54,.50),(1.13,1.11,1.08),.09)]
    elif key in ('J05','J06'):
        zones=[
            (0,3,(.56,.51,.48),(1.32,1.27,1.18),.14),
            (4,6,(.66,.71,.76),(1.17,.92,.75),.17),
            (8,10,(.58,.77,.86),(1.4,1.18,.67),.11),
            (11,13,(1.16,.59,.53),(.86,1.29,1.51),.06)]
    elif barrier:
        zones=[(0,0,(.61,.69,.77),(1.21,1.14,1.04),.21),
               (1,1,(.78,.73,.65),(1.02,1.06,1.13),.09)]
    else:
        zones=[
            (0,1,(.55,.62,.69),(1.17,1.13,1.09),.21),
            (4,5,(.63,.71,.78),(1.16,1.32,1.41),.17),
            (7,7,(.68,.65,.64),(1.14,1.16,1.21),.15),
            (8,9,(.41,.56,.68),(1.38,1.19,.98),.07),
            (12,13,(.49,.54,.57),(1.14,1.12,1.05),.19),
            (14,15,(.61,.58,.55),(1.14,1.08,.99),.12)]

    for i,(first,last,a,b,wear) in enumerate(zones):
        y=720*i+930
        distance=unary('Abs',add(index,-.5*(first+last),-4140,y),-3900,y)
        weight=unary('Saturate',add(mul(distance,-1,-3680,y),1+.5*(last-first),-3460,y),-3240,y)
        # Different phase per finish. The random input is constant on each
        # instance, so both split-screen views see the same shutters and roof.
        age=unary('Frac',add(mul(random,1.7+.74*i,-4060,y+280),.381*i,-3790,y+280),-3470,y+280)
        swatch=mix(rgb(a,-3090,y+100),rgb(b,-3090,y+328),age,-2840,y+158)
        colour=mix(colour,swatch,weight,-2070,y)
        delta=mul(add(age,-.46,-3110,y+523),wear,-2840,y+521)
        rough=add(rough,mul(delta,weight,-2560,y+414),-2080,y+402)
    result=node('Multiply',-415,-442)
    link(base,result,'A','RGB')
    link(colour,result,'B')
    output(result,'BASE_COLOR')
    output(norm,'NORMAL','RGB')
    output(orm,'AMBIENT_OCCLUSION','R')
    output(orm,'METALLIC','B')
    output(unary('Saturate',rough,-516,534),'ROUGHNESS')
    output(node('Constant',-252,782,r=.41),'SPECULAR')


def rebuild(key,outcrop=False):
    folder=FIELD+'/'+key
    src=ROOT/'Assets/Environment/Work'/key/'V02/Textures'
    mat=LIB.load_asset(folder+'/M_'+key)
    if not isinstance(mat,ue.Material):
        raise RuntimeError('Expected editable M_'+key)
    kinds=('BaseColor','Normal','ORM')
    jobs=[]
    for kind in kinds:
        path=src/f'T_{key}_Weathered_{kind}.png'
        if not path.is_file():
            raise FileNotFoundError(path)
        job=ue.AssetImportTask()
        for prop,value in dict(filename=str(path),destination_path=folder,automated=True,
                               replace_existing=True,save=False).items():
            job.set_editor_property(prop,value)
        jobs.append(job)
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks(jobs)
    maps=[]
    for job,kind,comp in zip(jobs,kinds,('TC_DEFAULT','TC_NORMALMAP','TC_MASKS')):
        tex=LIB.load_asset(folder+f'/T_{key}_Weathered_{kind}')
        if not isinstance(tex,ue.Texture2D) or not job.get_objects():
            raise RuntimeError('Atlas failed '+key+' '+kind)
        tex.set_editor_property('compression_settings',getattr(ue.TextureCompressionSettings,comp))
        tex.set_editor_property('srgb',kind=='BaseColor')
        if kind=='Normal':
            tex.set_editor_property('flip_green_channel',False)
        save(tex)
        maps.append(tex)
    GRAPH.delete_all_material_expressions(mat)
    mat.set_editor_property('used_with_instanced_static_meshes',True)
    mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_OPAQUE)

    def node(cls,x,y,**args):
        obj=GRAPH.create_material_expression(mat,getattr(ue,'MaterialExpression'+cls),x,y)
        for prop,val in args.items():
            obj.set_editor_property(prop,val)
        return obj

    def link(a,b,pin,ch=''):
        if not GRAPH.connect_material_expressions(a,ch,b,pin):
            raise RuntimeError(key+' '+pin)

    def output(expr,pin,ch=''):
        if not GRAPH.connect_material_property(expr,ch,getattr(ue.MaterialProperty,'MP_'+pin)):
            raise RuntimeError(key+' '+pin)

    base,norm,orm=[node('TextureSample',-1040,i*408-520,texture=tex,
                       sampler_type=getattr(ue.MaterialSamplerType,'SAMPLERTYPE_'+s))
                   for i,(tex,s) in enumerate(zip(maps,('COLOR','NORMAL','MASKS')))]
    if outcrop:
        outcrop_finish(key,node,link,output,base,norm,orm)
        GRAPH.recompile_material(mat)
        save(mat)
        ue.log('Alpes Outcrop Hamlet ready '+key)
        return
    # Stable variations in age and UV bleaching across instanced buildings.
    random=node('PerInstanceRandom',-1240,-760)
    tint=node('LinearInterpolate',-707,-732)
    if key in ('H01','H02','J04'):
        tones=((.62,.71,.79),(1.08,.98,.85))
    else:
        tones=((.76,.81,.87),(1.03,1.,.98))
    for i,(tone,pin) in enumerate(zip(tones,('A','B'))):
        link(node('Constant3Vector',-1000,-1110+i*195,constant=ue.LinearColor(*tone,1.)),tint,pin)
    link(random,tint,'Alpha')
    colour=node('Multiply',-350,-480)
    link(base,colour,'A','RGB')
    link(tint,colour,'B')
    output(colour,'BASE_COLOR')
    output(norm,'NORMAL','RGB')
    for pin,ch in [('AMBIENT_OCCLUSION','R'),('ROUGHNESS','G'),('METALLIC','B')]:
        output(orm,pin,ch)
    output(node('Constant',-250,380,r=.38),'SPECULAR')
    GRAPH.recompile_material(mat)
    save(mat)
    ue.log('Alpes Hamlet ready '+key)


if __name__=='__main__':
    command=ue.SystemLibrary.get_command_line()
    outcrop=ue.SystemLibrary.parse_param(command,'OutcropImport')
    subset=[key for key in KEYS if ue.SystemLibrary.parse_param(command,'Look'+key)]
    for ident in subset or KEYS:
        rebuild(ident,outcrop)
    ue.log('Alpes Hamlet imported '+','.join(subset or KEYS))
