"""Alpes woodland. -GladeImport includes the Habitat ground cover and tree forms."""
import unreal as ue
import runpy
from pathlib import Path

surface_path = runpy.run_path(str(Path(ue.Paths.project_dir()).resolve() / "Scripts/Import/environment_paths.py"))["surface_path"]


ROOT = '/Game/RidgeRide/Environment/Field/'
LIB = ue.EditorAssetLibrary
GRAPH = ue.MaterialEditingLibrary
# Original atlas names remain valid for the material-only revisions.
JOBS = {
    'K01': ('K01Tree',), 'K02': ('K02Tree',), 'K03': ('K03Brush',),
    'H03': ('H03Tree',), 'H04': ('H04Tree',),
    'B01': ('Bark','Sprays','Far/Crown'),
    'G03': ('Meadow',), 'G04': ('Fern',),
    'J01': ('Traverse/M_TraverseGrass',), 'J02': ('J02Mat',), 'J03': ('J03Mat',)
}
# Minimum survival on the least suitable ground, and suitability channel.
HABITAT = {'J01':(.39,'G'),'G03':(.34,'G'),'J02':(.22,'R'),
           'G04':(.20,'R'),'K03':(.25,'R')}
# Asset heights in cm, excluding buried roots. B01 shares one deformation
# across its bark, foliage and distant proxy materials.
HEIGHT = {'K01':1907.,'K02':1108.,'H03':1700.,'H04':1134.,'B01':1260.}


def load(path):
    obj = LIB.load_asset(surface_path(('/Game/RidgeRide/Maps/Alpes/Field/' if path.startswith('Traverse/') else ROOT)+path))
    if not obj:
        raise RuntimeError('Missing woodland asset '+path)
    return obj


def rebuild(key, name, habitat=False, glade=False):
    path = name if key=='J01' else key+'/'+name
    tex_path = (key+'/T_'+key+'_Foliage' if key in ('K01','K02','K03','H03','J01','J02','J03')
                else path+'_BaseColor')
    mat, albedo = load(path), load(tex_path)
    bark = name=='Bark'
    mixed = key in ('K01','K02','K03','H03','H04')
    crown = key in HEIGHT
    broad = key in ('K02','H04')
    litter = key=='J03'
    GRAPH.delete_all_material_expressions(mat)
    mat.set_editor_property('used_with_instanced_static_meshes',True)
    if crown:
        # Extend cluster culling bounds and cap offsets for Nanite. Restore
        # the old bounds when deliberately rebuilding the original materials.
        mat.set_editor_property('max_world_position_offset_displacement',138. if glade else 0.)
        if glade and key in ('B01','H04'):
            GRAPH.set_material_usage(mat,ue.MaterialUsage.MATUSAGE_NANITE)
    mat.set_editor_property('two_sided',not bark)
    mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_OPAQUE if bark else ue.BlendMode.BLEND_MASKED)
    clip = .34 if key in ('G03','G04','B01') else .51 if key=='J01' else .44 if key=='K03' else .49 if key.startswith('H') else .47 if crown else .46
    mat.set_editor_property('opacity_mask_clip_value',clip)

    def node(kind,x,y,**props):
        p=GRAPH.create_material_expression(mat,getattr(ue,'MaterialExpression'+kind),x,y)
        for attr,value in props.items():
            p.set_editor_property(attr,value)
        return p

    def link(a,b,pin='',channel=''):
        if not GRAPH.connect_material_expressions(a,channel,b,pin):
            raise RuntimeError(f'{path} failed {a} to {b} {pin}')

    def output(a,pin):
        if not GRAPH.connect_material_property(a,'',getattr(ue.MaterialProperty,'MP_'+pin)):
            raise RuntimeError(f'{path} output {pin}')

    def op(kind,a,b,x,y,chan=''):
        p=node(kind,x,y)
        link(a,p,'A',chan)
        if isinstance(b,(int,float)):
            p.set_editor_property('const_b',float(b))
        else:
            link(b,p,'B')
        return p

    def mul(*args):
        return op('Multiply',*args)

    def add(*args):
        return op('Add',*args)

    def sat(a,x,y):
        p=node('Saturate',x,y)
        link(a,p)
        return p

    def vec(rgb,x,y):
        return node('Constant3Vector',x,y,constant=ue.LinearColor(*rgb,1.))

    def mix(a,b,t,x,y):
        p=op('LinearInterpolate',a,b,x,y)
        link(t,p,'Alpha')
        return p

    def mask(a,x,y,r=False,g=False,b=False,alpha=False):
        p=node('ComponentMask',x,y,r=r,g=g,b=b,a=alpha)
        link(a,p)
        return p

    uv=node('TextureCoordinate',-4320,0)
    u=mask(uv,-4110,0,r=True)
    v=mask(uv,-4110,205,g=True)
    seed=node('PerInstanceRandom',-3710,-790)
    atlas=node('TextureSample',-2420,-1380,texture=albedo)
    if mixed or key=='J02':
        start,scale = (.375,192.) if mixed else (.036,64.)
        leaf=sat(mul(add(u,-start,-3900,0),scale,-3670,0),-3430,0)
    else:
        leaf=node('Constant',-3430,0,r=0. if bark or litter else 1.)
    row=node('Frac',-3630,260)
    link(mul(v,2.,-3890,260),row)
    tip=node('OneMinus',-3410,260)
    link(row,tip)
    if litter or key=='B01':
        tip=node('Constant',-3410,415,r=.5)
    world=node('WorldPosition',-4520,-2030)
    if glade and crown:
        # The HISM vertex stage provides an instance origin. Deform the whole
        # cross-section, so branches stay attached through both LODs. Keep
        # the first 2.2 m (including the collision trunk) completely fixed.
        origin=node('ObjectPositionWS',-7150,-700)
        delta=op('Subtract',world,origin,-6900,-970)
        height=mask(delta,-6700,-1070,b=True)
        progress=sat(mul(add(height,-220.,-6490,-1070),1./(HEIGHT[key]-220.),-6280,-1070),-6070,-1070)
        def rank(scale,y):
            frac=node('Frac',-6310,y)
            link(mul(seed,scale,-6510,y),frac)
            return frac
        # Each instance has its own lean in two axes, height response and
        # spread. A second, slower bend offsets the mid-crown from its tip.
        direction=node('AppendVector',-6050,-225)
        link(rank(7.,-330),direction,'A')
        link(rank(17.,-125),direction,'B')
        lean=node('AppendVector',-5830,-225)
        link(direction,lean,'A')
        link(rank(29.,80),lean,'B')
        scale=vec((126.,126.,158.) if broad else (174.,174.,210.),-5600,-30)
        drift=mul(add(lean,-.5,-5590,-230),scale,-5370,-230)
        bend=mul(drift,mul(progress,progress,-5680,-690),-5150,-540)
        # A band of suppressed growth changes the conical silhouette. Its
        # axis is oblique in world space so it cannot form horizontal rings.
        phase=op('DotProduct',delta,vec((.0013,-.0018,.00145),-6930,-1560),-6600,-1420)
        wave=node('Sine',-6060,-1420)
        link(add(phase,seed,-6300,-1420),wave)
        envelope=sat(mul(progress,2.35,-5810,-1210),-5600,-1210)
        width=add(mul(add(rank(41.,-2020),-.5,-6040,-2020),.39,-5780,-2020),
                  mul(wave,.12,-5800,-1610),-5500,-1790)
        radial=mul(delta,vec((1.,1.,0.),-5610,-1510),-5320,-1530)
        spread=mul(radial,mul(width,envelope,-5130,-1740),-4900,-1600)
        output(add(spread,bend,-4590,-1120),'WORLD_POSITION_OFFSET')
        # Transfer one slow variation per vertex. The foliage remains fixed
        # across both eyes and shadow passes, without another texture lookup.
        vigour=node('VertexInterpolator',-5140,-2650)
        local=add(mul(wave,.27,-5600,-2700),mul(progress,.35,-5600,-2480),-5370,-2650)
        link(local,vigour)
    elif mixed or key in ('J01','J02','G03','G04'):
        end=mul(leaf,tip,-2950,345)
        shift=mul(add(seed,-.5,-2930,640),end,-2680,360)
        bend=(30.,-21.,53.) if crown else (15.,-9.,16.)
        output(mul(shift,vec(bend,-2500,530),-2210,350),'WORLD_POSITION_OFFSET')

    # Field and understory both follow the georeferenced cover used by the
    # terrain. Small continuous patches break up the outlines of grass clumps.
    xy=mask(world,-4310,-2030,r=True,g=True)
    slope=node('Constant2Vector',-4310,-1750,r=-1/1411200.,g=-1/1058400.)
    grid=add(mul(xy,slope,-4080,-1920),.5,-3830,-1920)
    cover=node('TextureSample',-3610,-1920,texture=load('Traverse/T_RidgeBasin_BaseColor'),
               sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS)
    link(grid,cover,'UVs')
    sun=add(mul(cover,2.72,-3340,-1890,'G'),-.64,-3110,-1890)
    dry=sat(add(sun,mul(seed,.43,-3090,-1610),-2830,-1800),-2590,-1810)
    if broad:
        cool,warm=(.31,.44,.66),(.54,.63,.61)
    elif crown:
        cool,warm=(.61,.76,.97),(.95,.96,.79)
    elif litter:
        cool,warm=(.63,.73,.83),(.91,.84,.77)
    elif key in ('K03','G04','J02'):
        cool,warm=(.46,.59,.79),(.71,.75,.71)
    else:
        cool,warm=(.51,.64,.78),(.76,.83,.76)
    tone=mix(vec(cool,-2310,-1950),vec(warm,-2310,-1700),dry,-2070,-1810)
    if glade and crown and not bark:
        # Local exposure follows both the existing basin map and the crown
        # profile. Keep shaded branch bases cool and sunlit ends warmer.
        light=sat(add(add(mul(dry,.46,-4130,-2670),mul(vigour,.56,-4130,-2460),-3890,-2650),
                      mul(rank(23.,-3050),.41,-3880,-2950),-3630,-2650),-3390,-2650)
        shift=mix(vec((.67,.78,.95),-3150,-2850),vec((1.39,1.19,.88),-3150,-2620),light,-2820,-2660)
        tone=mul(tone,shift,-1860,-2210)
    growth=add(mul(tip,.32,-2850,58),.80,-2650,58)
    shade=mul(tone,growth,-1830,-1660)
    strength=add(mul(seed,.34,-2260,-675),.80,-1990,-645)
    bark_tint=mul(vec((.84,.91,1.01),-1940,-430),strength,-1690,-490)
    tint=mix(bark_tint,shade,leaf,-1420,-1340) if not litter else shade
    tinted=mul(atlas,tint,-1190,-1310,'RGB')
    grey=op('DotProduct',tinted,vec((.213,.715,.072),-1210,-1090),-971,-1290)
    colour=mix(tinted,grey,node('Constant',-969,-1080,r=.21 if broad else .12),-733,-1250)
    if crown:
        dist=node('Distance',-1880,1220)
        link(world,dist,'A')
        link(node('CameraPositionWS',-2200,1480),dist,'B')
        # Tree instances extend beyond the last dynamic shadow cascade.
        fade=sat(mul(add(dist,-7200.,-1610,1200),1/15600.,-1390,1200),-1160,1200)
        attenuation=add(mul(fade,-.50 if broad else -.30,-960,1190),1.,-746,1190)
        colour=mul(colour,attenuation,-482,-1230)
    else:
        sample=node('TextureSample',-3350,990,texture=load('Traverse/T_Duff_BaseColor'),
                    sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
        link(mul(xy,1/760.,-3610,990),sample,'UVs')
        soil=sat(mul(sample,4.5,-3050,960,'G'),-2820,970)
        variation=add(mul(soil,.38,-2530,935),.79,-2310,910)
        colour=mul(colour,variation,-480,-1100)
    output(colour,'BASE_COLOR')
    if not bark:
        # Avoid cutting away trunks or litter at low detail.
        alpha=mul(atlas,1.,-1950,-135,'A')
        density=add(mul(seed,.12 if crown else .22,-1710,-81),.94 if crown else .88,-1500,-94)
        if glade and crown:
            # Restrict thinning to the foliage channel. Ease it off on distant
            # crowns as the coverage mips merge; never erase an entire tree.
            growth=add(add(mul(vigour,.60,-2720,1690),.69,-2490,1690),
                       mul(rank(13.,-3370),.40,-2480,1480),-2250,1660)
            sparse=mul(density,growth,-2050,1620)
            density=mix(sparse,density,fade,-1350,1520)
        if not crown and not litter:
            density=mul(density,variation,-1280,-80)
        amount=mix(node('Constant',-1130,161,r=1.),density,leaf,-925,-80)
        if habitat and key in HABITAT:
            # Instance origins come from the vertex stage. A per-pixel world
            # lookup would cut individual leaves and leave detached tips.
            minimum,channel=HABITAT[key]
            origin=mask(node('ObjectPositionWS',-5580,3500),-5360,3500,r=True,g=True)
            offset=node('Constant2Vector',-5330,3700,r=-89600.,g=313600.)
            relative=add(origin,offset,-5100,3500)
            coord=add(mul(relative,1./358400.,-4890,3500),.5/4096.,-4670,3500)
            lookup=node('VertexInterpolator',-4450,3500)
            link(coord,lookup)
            habitat_map=node('TextureSample',-4170,3130,texture=load('Traverse/T_Habitat_Masks'),
                             sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS,
                             sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS,
                             mip_value_mode=ue.TextureMipValueMode.TMVM_MIP_LEVEL,const_mip_value=0)
            link(lookup,habitat_map,'UVs')
            # Fade out over the last 8 texels on all four sides. Clamp keeps
            # distant samples valid, but must never extend the mask off-map.
            edge=node('Abs',-4000,3810)
            link(add(lookup,-.5,-4210,3810),edge)
            boundary=op('Max',mask(edge,-3780,3740,r=True),mask(edge,-3780,3940,g=True),-3540,3800)
            weight=sat(mul(add(boundary,-.5,-3320,3800),-512.,-3100,3800),-2860,3800)
            missing=add(mul(habitat_map,-1.,-3800,3140,channel),1.,-3590,3140)
            removal=mul(mul(missing,1.-minimum,-3340,3140),weight,-2630,3180)
            # Decorrelate the thinning decision from the existing tint and
            # tip displacement, both of which use the raw instance random.
            rank=node('Frac',-2650,3480)
            link(mul(seed,7.,-2880,3470),rank)
            keep=node('Step',-2380,3220)
            link(removal,keep,'Y')
            link(rank,keep,'X')
            amount=mul(amount,keep,-760,172)
        output(mul(alpha,amount,-650,-50),'OPACITY_MASK')
    if mixed or bark:
        # Apply the reviewed B01 bark microrelief to the solid wood panel.
        bark_uv=uv if bark else mul(uv,node('Constant2Vector',-2230,2250,r=2.667,g=2.1),-1970,2130)
        normal=node('TextureSample',-1680,2100,texture=load('B01/Bark_Normal'),
                    sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,
                    sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        link(bark_uv,normal,'UVs')
        flat=vec((0.,0.,1.),-1380,2400)
        output(mix(mix(normal,flat,node('Constant',-1470,2610,r=.39),-1090,2130),flat,leaf,-720,2140),'NORMAL')
    output(add(mul(leaf,-.135,-1000,470),.925,-761,470),'ROUGHNESS')
    output(add(mul(leaf,.066,-1000,698),.105,-761,698),'SPECULAR')
    # Thin foliage scatters light through the leaf. Dark bark and the dry
    # ground litter have no transmitted component or emissive contribution.
    model=getattr(ue.MaterialShadingModel,'MSM_TWO_SIDED_FOLIAGE',None)
    if model is not None and not bark and not litter:
        mat.set_editor_property('shading_model',model)
        through=mul(leaf,.23 if crown else .29,-852,1660)
        output(mul(colour,through,-540,1700),'SUBSURFACE_COLOR')
    # Approximate the small amount of bounced skylight missing inside
    # overlapping grass cards. Keep the stems and the forest floor dark.
    if key in ('J01','G03','J02','G04','K03'):
        fill=mul(leaf,.066 if key in ('G03','J01') else .044,-680,2920)
        output(mul(colour,fill,-430,2920),'EMISSIVE_COLOR')
    GRAPH.recompile_material(mat)
    for _ in range(3):
        if LIB.save_loaded_asset(mat,only_if_is_dirty=False):
            ue.log(f'Alpes woodland ready {path}')
            return
    raise RuntimeError('Failed to save '+path)


def main():
    cmd=ue.SystemLibrary.get_command_line()
    glade=ue.SystemLibrary.parse_param(cmd,'GladeImport')
    habitat=glade or ue.SystemLibrary.parse_param(cmd,'HabitatImport')
    selected=[key for key in JOBS if ue.SystemLibrary.parse_param(cmd,'Look'+key)]
    allowed=(*HABITAT,*HEIGHT) if glade else HABITAT if habitat else JOBS
    keys=selected or allowed
    if not set(keys).issubset(allowed):
        raise ValueError('Unsupported woodland selection '+','.join(keys))
    for key in keys:
        for name in JOBS[key]:
            rebuild(key,name,habitat,glade)
    ue.log('Alpes woodland imported '+','.join(keys))


if __name__=='__main__':
    main()
