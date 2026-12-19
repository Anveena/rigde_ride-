"""Create the race snow surface. Use ExecutePythonScript in the UE editor."""
from pathlib import Path
import unreal as ue

surface_path = runpy.run_path(str(Path(ue.Paths.project_dir()).resolve() / "Scripts/Import/environment_paths.py"))["surface_path"]

src=Path(ue.Paths.project_dir()).resolve()/'Assets/Environment/Work/E01/V01/Textures'
folder='/Game/RidgeRide/Environment/Field/E01'
lib=ue.EditorAssetLibrary
tools=ue.AssetToolsHelpers.get_asset_tools()
graph=ue.MaterialEditingLibrary
name='M_Piste'
detail=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'DetailImport')
vista=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'VistaImport')
glade=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'GladeImport')
habitat=glade or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'HabitatImport')
banks=habitat or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'BanksImport')
outcrop_pass=banks or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'OutcropImport')
daylight=outcrop_pass or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'DaylightImport')
terrain_only=habitat or (daylight and ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'TerrainOnly'))
valley=daylight or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'ValleyImport')
grove=valley or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'GroveImport')
strata=grove or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'StrataImport')
traverse=strata or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'TraverseImport')
landform=traverse or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'ReliefImport')
vista=vista or landform
snow_folder=folder
soil_folder=folder.replace('/E01','/G05')
if vista:
    detail=True
    src=src.parents[2]/'H05/V01/Textures'
    folder=folder.replace('/E01','/H05')
    name='M_Vista'
elif detail:
    src=src.parents[2]/'G05/V01/Textures'
    folder=folder.replace('/E01','/G05')
    name='M_Alpine'
landscape_folder=folder
if landform:
    src=src.parents[2]/'K05/V01/Textures'
    folder=folder.replace('/H05','/K05')
    name='M_Landform'
if traverse:
    src=Path(ue.Paths.project_dir()).resolve()/'Assets/Maps/Alpes/Traverse/Textures'
    folder='/Game/RidgeRide/Maps/Alpes/Field/Traverse'
    name='M_Traverse'
jobs=[]
imported=set()
strata_maps={'T_RidgeShape_Masks','T_RidgeBasin_BaseColor'} | {
    f'T_{base}_{kind}' for base in ('Shale','Loam','Firn') for kind in ('BaseColor','Normal')}
grove_maps={'T_Spur_Masks','T_Grounding_Masks'}
valley_maps={'T_Valley_BaseColor'} | {
    f'T_{base}_{kind}' for base in ('Sward','Duff') for kind in ('BaseColor','Normal')}
if grove:
    strata_maps.update(grove_maps)
if valley:
    strata_maps.update(valley_maps)
weather={'T_Weather_Normal','T_Weather_Masks'}
if daylight:
    strata_maps.update(weather)
refresh=weather if daylight else valley_maps if valley else grove_maps
if terrain_only:
    refresh=set()
if outcrop_pass:
    fissures={'T_Fissure_Masks','T_Fissure_Normal'}
    strata_maps.update(fissures)
    refresh=refresh | fissures
if banks:
    humus={'T_Shoulder_Masks','T_Humus_BaseColor','T_Humus_Normal','T_Humus_Masks'}
    strata_maps.update(humus)
    refresh=humus
if habitat:
    habitat_atlas='T_Glade_Masks' if glade else 'T_Habitat_Masks'
    refresh={habitat_atlas}
    strata_maps.update(refresh)
    absent=[s for s in sorted(strata_maps-refresh) if not lib.does_asset_exist(surface_path(folder+'/'+s))]
    if absent: raise RuntimeError(f'Import Banks surfaces before Habitat: {absent}')
if strata:
    missing=strata_maps-{p.stem for p in src.glob('*.png')}
    if missing: raise RuntimeError(f'Missing surface inputs {missing}')
for file in sorted(src.glob('*.png')):
    if traverse and file.stem not in (strata_maps if strata else {'T_Basin_BaseColor'}): continue
    if not file.stem.endswith(('_BaseColor','_Normal','_Masks')): continue
    if grove and file.stem not in refresh and lib.does_asset_exist(surface_path(folder+'/'+file.stem)):
        continue
    if not strata and lib.does_asset_exist(surface_path(folder+'/'+file.stem)): continue
    job=ue.AssetImportTask()
    job.set_editor_property("replace_existing",strata)
    job.set_editor_property("filename",str(file))
    job.set_editor_property("destination_path",surface_path(folder+"/"+file.stem).rsplit("/",1)[0])
    job.set_editor_property("automated",True)
    job.set_editor_property("save",True)
    jobs.append(job)
    imported.add(file.stem)
if jobs: tools.import_asset_tasks(jobs)
if habitat and (imported!=refresh or not jobs[0].get_objects()):
    raise RuntimeError('Failed to import '+habitat_atlas)
if strata:
    for stem in sorted(imported):
        tex=lib.load_asset(surface_path(folder+'/'+stem))
        if not tex: raise RuntimeError(stem)
        if stem.endswith('_Normal'):
            tex.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_NORMALMAP)
            tex.set_editor_property('srgb',False)
            tex.set_editor_property('flip_green_channel',False)
        elif stem=='T_Shoulder_Masks':
            tex.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_GRAYSCALE)
            tex.set_editor_property('srgb',False)
            tex.set_editor_property('never_stream',True)
        elif stem.endswith('_Masks'):
            tex.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_MASKS)
            tex.set_editor_property('srgb',False)
            tex.set_editor_property('never_stream',stem=='T_RidgeShape_Masks')
        else:
            tex.set_editor_property('srgb',True)
        if not lib.save_loaded_asset(tex,only_if_is_dirty=False): raise RuntimeError(stem)
path=folder+'/'+name
if lib.does_asset_exist(path):
    mat=lib.load_asset(path)
    graph.delete_all_material_expressions(mat)
else:
    mat=tools.create_asset(name,folder,ue.Material,ue.MaterialFactoryNew())

def node(kind,x,y,**props):
    obj=graph.create_material_expression(mat,getattr(ue,'MaterialExpression'+kind),x,y)
    for k,v in props.items(): obj.set_editor_property(k,v)
    return obj

def link(a,b,pin,channel=''):
    if not graph.connect_material_expressions(a,channel,b,pin):
        raise RuntimeError(f'Failed {a} {channel} -> {b} {pin}')

def output(a,prop):
    if not graph.connect_material_property(a,'',getattr(ue.MaterialProperty,'MP_'+prop)):
        raise RuntimeError(prop)

def mix(a,b,weight,x,y):
    obj=node('LinearInterpolate',x,y)
    link(a,obj,'A')
    link(b,obj,'B')
    link(weight,obj,'Alpha')
    return obj

# UV0 is in four metre world squares. UV1 follows the local direction of travel.
uv=[node('TextureCoordinate',-2050,i*410,coordinate_index=i) for i in range(4)]
def weight(i):
    mask=node('ComponentMask',-1760,960+180*i,r=i%2==0,g=i%2==1,b=False,a=False)
    link(uv[2+i//2],mask,'')
    return mask
powder,groom,rut,snow=[weight(i) for i in range(4)]
if detail:
    tint=node('VertexColor',-2750,-1000)
    stone,duff,worn,value=[node('Multiply',-2440,-1000+i*175,const_b=scale)
                           for i,scale in enumerate([1.,1.,1.,1.40])]
    for attr,pin in zip([stone,duff,worn,value],"RGBA"):
        link(tint,attr,'A',pin)
    # Longitudinal UV1 has four times the cross-track frequency of UV0.
    wheel=node('Multiply',-2380,-1400)
    link(uv[1],wheel,'A')
    link(node('Constant2Vector',-2610,-1490,r=.25,g=1.),wheel,'B')
def scale(source,factor,x,y):
    op=node('Multiply',x,y,const_b=factor)
    link(source,op,'A')
    return op

if vista:
    # Use continuous world coordinates for outcrops, independent of tile UV resets.
    world=node('WorldPosition',-3600,2000)
    plane=node('ComponentMask',-3400,2000,r=True,g=True,b=False,a=False)
    link(world,plane,'')
    # Offset both axes at two independent scales. Use the same continuous
    # mapping on fine patches and the DEM, including matching normal maps.
    relief_uv=plane
    for row,(u,v,amplitude) in enumerate(((22700.,34500.,1680.),(8900.,11300.,493.))):
        y=2360+row*470
        phase=node('Multiply',-4960,y)
        link(plane,phase,'A')
        link(node('Constant2Vector',-5150,y,r=1./u,g=1./v),phase,'B')
        wave=node('Sine',-4730,y)
        link(phase,wave,'')
        a=node('ComponentMask',-4550,y,r=False,g=True,b=False,a=False)
        b=node('ComponentMask',-4550,y+170,r=True,g=False,b=False,a=False)
        link(wave,a,'')
        link(wave,b,'')
        offset=node('AppendVector',-4370,y)
        link(a,offset,'A')
        link(b,offset,'B')
        combined=node('Add',-3920,y)
        link(relief_uv,combined,'A')
        link(scale(offset,amplitude,-4170,y),combined,'B')
        relief_uv=combined
    # Packed snow and paved streets never overlap. Negative values carry paving.
    paved=node('Saturate',-2200,2750)
    link(scale(groom,-1.,-2440,2750),paved,'')
    cord=node('Saturate',-2200,2980)
    link(groom,cord,'')
    groom=cord

if strata:
    def product(a,b,x,y):
        p=node('Multiply',x,y)
        link(a,p,'A')
        link(b,p,'B')
        return p

    def bias(a,k,x,y):
        p=node('Add',x,y,const_b=k)
        link(a,p,'A')
        return p

    def clamp01(a,x,y):
        p=node('Saturate',x,y)
        link(a,p,'')
        return p

    def channel(obj,pin,x,y):
        p=node('ComponentMask',x,y,r=pin=='R',g=pin=='G',b=pin=='B',a=False)
        link(obj,p,'')
        return p

    # Address the centres of the 1009 x 757 DEM texels. Sampling at explicit
    # LOD 0 keeps both sides of a patch boundary at the same elevation.
    step=node('Constant2Vector',-5100,5000,r=-1./(1400.*1009),g=-1./(1400.*757))
    coord_shape=bias(product(plane,step,-4850,4920),.5,-4680,4920)
    shape=node('TextureSample',-4440,4800,texture=lib.load_asset(surface_path(folder+'/T_RidgeShape_Masks')),
               sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS,
               sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS,
               mip_value_mode=ue.TextureMipValueMode.TMVM_MIP_LEVEL,const_mip_value=0)
    link(coord_shape,shape,'UVs')
    distance=node('Distance',-4440,5460)
    link(world,distance,'A')
    link(node('CameraPositionWS',-4730,5520),distance,'B')
    distant=clamp01(scale(bias(distance,-22000.,-4180,5380),1./38000.,-3940,5380),-3700,5380)
    geom=bias(channel(shape,'R',-4170,4730),-128./255.,-3880,4730)
    vertical=node('Constant3Vector',-3440,4870,constant=ue.LinearColor(0.,0.,1580.,1.))
    world_offset=product(product(geom,distant,-3420,4610),vertical,-3100,4640)
    if banks:
        # Exactly one texel per 87.5 cm grid vertex. Black border and clamp
        # ensure no displacement elsewhere on the mountain.
        topo=node('TextureSample',-4160,13840,texture=lib.load_asset(surface_path(folder+'/T_Shoulder_Masks')),
                  sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS,
                  sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE,
                  mip_value_mode=ue.TextureMipValueMode.TMVM_MIP_LEVEL,const_mip_value=0)
        coordinates=node('Add',-4560,13840)
        link(scale(plane,1./358400.,-4850,13690),coordinates,'A')
        link(node('Constant2Vector',-4850,13980,r=-.25+.5/4096,g=.875+.5/4096),coordinates,'B')
        link(coordinates,topo,'UVs')
        drop=channel(topo,'R',-3870,13890)
        delta=product(drop,node('Constant3Vector',-3600,14190,constant=ue.LinearColor(0.,0.,-4.7,1.)),-3310,13960)
        blend=node('Add',-3020,13960)
        link(world_offset,blend,'A')
        link(delta,blend,'B')
        world_offset=blend
    output(world_offset,'WORLD_POSITION_OFFSET')
    bare=channel(shape,'G',-4140,5030)
    hollow=channel(shape,'B',-3890,5150)
    snow=product(snow,bias(scale(bare,-.93,-3510,5100),1.,-3300,5100),-3030,5170)
    macro=bias(scale(clamp01(scale(distance,1./12500.,-3970,5620),-3770,5620),
                     .40,-3510,5610),.26,-3260,5600)

if grove:
    def mask_at(name, extent, origin, y):
        inv=node('Constant2Vector',-5350,y+150,r=1./extent[0],g=1./extent[1])
        shift=node('Constant2Vector',-5040,y+230,r=origin[0],g=origin[1])
        uv_map=node('Add',-4680,y)
        link(product(plane,inv,-5060,y),uv_map,'A')
        link(shift,uv_map,'B')
        tex=node('TextureSample',-4410,y,texture=lib.load_asset(surface_path(folder+'/'+name)),
                 sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS,
                 sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
        link(uv_map,tex,'UVs')
        return tex

    spur=mask_at('T_Spur_Masks',(-1411200.,-1058400.),(.5,.5),6190)
    cast=channel(spur,'R',-4140,6000)
    exposed=channel(spur,'G',-4140,6180)
    facets=channel(spur,'B',-4140,6380)
    footprint=mask_at('T_Grounding_Masks',(921600.,409600.),(3584./9216.,3328./4096.),7000)
    contact=channel(footprint,'R',-4140,6810)
    litter=channel(footprint,'G',-4140,7000)
    apron=channel(footprint,'B',-4140,7190)
    # Exposed outcrops break the snowline. The road shoulder stays in its
    # original place. A second world-space field determines worn margins.
    snow=product(snow,bias(scale(exposed,-.89,-3830,6180),1.,-3590,6180),-3150,6180)
    duff=mix(duff,node('Constant',-3530,6920,r=.98),litter,-3140,6920)
    margin=product(apron,bias(scale(contact,-.82,-3800,7420),1.,-3490,7420),-3180,7310)
    worn=mix(worn,node('Constant',-2780,7070,r=.59),scale(margin,.53,-2940,7310),-2480,7250)
    # Only distant terrain needs strong directional occlusion. Avoid doubling
    # dynamic shadows close to the rider and tint the indirect light cooler.
    shade=product(cast,bias(scale(distant,.65,-3730,5780),.35,-3520,5780),-3100,5880)
    cool=mix(node('Constant3Vector',-2850,5790,constant=ue.LinearColor(1.,1.,1.,1.)),
             node('Constant3Vector',-2850,5980,constant=ue.LinearColor(.52,.62,.78,1.)),shade,-2600,5910)
    relief=bias(scale(facets,1.04,-3760,6440),.48,-3480,6440)
    depth=product(bias(scale(contact,-.57,-2900,6650),1.,-2690,6650),
                  bias(scale(litter,-.28,-2860,6820),1.,-2640,6820),-2400,6660)
    lighting=product(product(cool,relief,-2040,6140),depth,-1760,6360)

if valley:
    def pigment(source, rgb, x,y):
        return product(source,node('Constant3Vector',x-240,y+110,
                                    constant=ue.LinearColor(*rgb,1.)),x,y)

    # Preserve worn lines as the grass and soil transition to distant cover.
    # Wider margins remain patchy. At speed the middle stays uninterrupted.
    forest_floor=duff
    worn=clamp01(bias(scale(worn,1.32,-1980,7100),-.082,-1760,7100),-1520,7100)
    cover_fade=clamp01(scale(bias(distance,-9800.,-2610,8020),1./25600.,-2410,8020),-2180,8020)
    wild=product(bias(scale(worn,-1.,-1760,7400),1.,-1500,7400),
                 bias(scale(paved,-1.,-1760,7630),1.,-1500,7630),-1260,7400)
    beyond=product(wild,cover_fade,-940,7630)
    # Emphasize broken rock at the snow edge while preserving the groomed line.
    broken=clamp01(bias(scale(snow,1.72,-1990,8430),-.36,-1720,8430),-1490,8430)
    snow=mix(broken,snow,groom,-1140,8420)

if outcrop_pass:
    # UV0 wraps every four metres at tile boundaries. Reconstruct its tangent
    # axes from the continuous world position for the longer material periods.
    metric=node('AppendVector',-4600,9450)
    link(channel(plane,'G',-4980,9230),metric,'A')
    link(scale(channel(plane,'R',-5090,9540),-1.,-4850,9550),metric,'B')
if daylight:
    def weather_map(label,sampler,y):
        layer=node('TextureSample',-3600,y,texture=lib.load_asset(surface_path(folder+'/T_Weather_'+label)),
                   sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,
                   sampler_type=sampler)
        coords=scale(metric,1./1600.,-3880,y) if outcrop_pass else scale(uv[0],.25,-3880,y)
        link(coords,layer,'UVs')
        return layer
    weathering=weather_map('Masks',ue.MaterialSamplerType.SAMPLERTYPE_MASKS,9460)
    mineral=channel(weathering,'R',-3280,9310)
    damp=channel(weathering,'G',-3280,9530)
    wind=channel(weathering,'B',-3280,9750)
    # Dapple the snow edge and soil shoulders, keeping steady contrast at
    # the centre of the line and at the lip of a groomed jump.
    inner=product(worn,bias(scale(worn,-1.,-2900,9100),1.,-2680,9100),-2460,9020)
    def plus(a,b,x,y):
        p=node('Add',x,y)
        link(a,p,'A')
        link(b,p,'B')
        return p
    grains=bias(mineral,-.49,-2890,9340)
    worn=clamp01(plus(worn,product(scale(grains,2.,-2620,9320),inner,-2220,9260),-2020,9270),-1800,9260)
    drift=bias(wind,-.5,-2930,9670)
    melt=product(snow,bias(scale(snow,-1.,-2680,9770),1.,-2460,9770),-2240,9760)
    snow=clamp01(plus(snow,product(melt,scale(drift,2.6,-2250,9990),-2000,9820),-1740,9840),-1470,9840)
    grain_weight=plus(scale(worn,.19,-2840,10250),bias(scale(paved,.16,-3040,10300),.26,-2810,10420),-2600,10350)
    grain_weight=mix(grain_weight,node('Constant',-2420,10600,r=.59),snow,-2120,10350)

if outcrop_pass:
    def fracture_map(label,sampler,y):
        sample=node('TextureSample',-3450,y,texture=lib.load_asset(surface_path(folder+'/T_Fissure_'+label)),
                    sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,sampler_type=sampler)
        link(scale(metric,1./640.,-3710,y),sample,'UVs')
        return sample
    fissure=fracture_map('Masks',ue.MaterialSamplerType.SAMPLERTYPE_MASKS,11630)
    grit=channel(fissure,'G',-3070,11600)
    split=channel(fissure,'R',-3070,11340)
    grit_r=channel(fissure,'B',-3070,11900)
    # Dry exposed shoulders crack the most. Snow and thick turf conceal them.
    earth=clamp01(plus(plus(stone,worn,-2800,12220),paved,-2570,12120),-2320,12120)
    open_ground=bias(scale(earth,.87,-2040,12100),.13,-1850,12100)
    clear=product(open_ground,bias(scale(snow,-1.,-2020,12340),1.,-1840,12340),-1610,12100)
    parched=bias(scale(damp,-.67,-2860,11190),1.,-2640,11190)
    gap=product(split,parched,-2370,11350)
    contrast=plus(scale(gap,-.82,-2120,11330),scale(bias(grit,-.50,-2450,11620),.97,-2170,11630),-1900,11380)
    detail_luma=bias(product(contrast,clear,-1640,11420),1.,-1350,11430)
    weathered=fracture_map('Normal',ue.MaterialSamplerType.SAMPLERTYPE_NORMAL,12850)
if banks:
    def humus_map(suffix,sampler,x,y):
        layer=node('TextureSample',x,y,texture=lib.load_asset(surface_path(folder+'/T_Humus_'+suffix)),
                   sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,sampler_type=sampler)
        link(uv[0],layer,'UVs')
        return layer
    organic=humus_map('Masks',ue.MaterialSamplerType.SAMPLERTYPE_MASKS,-3510,15310)
    chips=bias(channel(organic,'R',-3190,15120),-.5,-2950,15120)
    moss=channel(organic,'G',-3190,15380)
    scattered=plus(scale(chips,1.36,-2590,15230),scale(moss,.62,-2590,15570),-2290,15330)
    varied=product(duff,bias(scale(cover_fade,-1.,-2840,15780),1.,-2600,15780),-2350,15780)
    # Split the formerly blurred edge with the raised clods and moss in the
    # litter texture. Suppress the effect in the fully worn strip.
    erosion=product(product(scattered,inner,-1960,15260),varied,-1680,15410)
    worn=clamp01(plus(worn,scale(erosion,-2.8,-1440,15360),-1160,15350),-930,15350)
    organic_mix=clamp01(plus(scale(varied,.85,-1920,16000),product(moss,varied,-1910,16210),-1690,16030),-1460,16020)

if habitat:
    # Reuse the shoulder grid: (world XY in cm - [89600,-313600])/358400
    # + half a texel. Fade over the inner eight samples to avoid clamped
    # colours being extended across the rest of the mountain.
    habitat_texture=lib.load_asset(surface_path(folder+'/'+habitat_atlas))
    habitat_map=node('TextureSample',-5110,18160,texture=habitat_texture,
                     sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS,
                     sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
    link(coordinates,habitat_map,'UVs')
    brush=channel(habitat_map,'R',-4780,18020)
    grass=channel(habitat_map,'G',-4780,18220)
    canopy=channel(habitat_map,'B',-4780,18420)
    radius=node('Abs',-4900,18830)
    link(bias(coordinates,-.5,-5120,18830),radius,'')
    edge=node('Max',-4470,18830)
    link(channel(radius,'R',-4700,18720),edge,'A')
    link(channel(radius,'G',-4700,18980),edge,'B')
    inside=clamp01(bias(scale(edge,-512.,-4250,18830),255.9375,-4030,18830),-3820,18830)
    hard=plus(plus(stone,snow,-4900,19350),plus(paved,worn,-4900,19560),-4640,19450)
    protect=plus(scale(hard,1.55,-4420,19450),plus(contact,apron,-4430,19660),-4210,19500)
    free=clamp01(bias(scale(protect,-1.,-4000,19500),1.,-3790,19500),-3570,19500)
    patch=product(inside,free,-3250,19110)

    # Sparse undergrowth beneath trees leaves more exposed needles. Keep
    # moss on the better vegetated edges. Neither field uses trail distance.
    bedding=product(canopy,bias(scale(brush,-.64,-4460,17980),1.,-4240,17980),-3990,18140)
    shade=plus(scale(bedding,.60,-3740,18000),scale(brush,.22,-3740,18230),-3510,18130)
    humus_weight=product(patch,shade,-3050,18210)
    open_grass=product(grass,bias(scale(canopy,-.82,-4480,18590),1.,-4260,18590),-4020,18470)
    # Open-canopy gaps interrupt the dark needle layer with moss and dry
    # grass. Break up the low-frequency field with the existing soil detail.
    tufts=plus(scale(moss,.57,-3860,20100),scale(damp,.55,-3850,20300),-3620,20200)
    fringe=clamp01(bias(plus(scale(open_grass,1.34,-3630,19900),tufts,-3390,20000),
                        -.41,-3160,19950),-2940,19950)
    pasture=product(fringe,clamp01(scale(grass,5.,-3250,20210),-3040,20210),-2830,20210)
    # The alpha channel comes from surviving clump positions. Extend moss and
    # turf beyond their silhouette, with ragged edges on the litter texture.
    clumps=node('Multiply',-3860,21300,const_b=1.32)
    link(habitat_map,clumps,'A','A')
    mottled=product(clumps,bias(scale(scattered,.76,-3840,21590),.89,-3620,21590),-3390,21300)
    matting=product(patch,clamp01(mottled,-3180,21300),-2960,21300)
    sward_weight=mix(product(patch,scale(pasture,.78,-2610,19950),-2400,19950),
                     node('Constant',-2370,21290,r=.88),matting,-2110,19950)
    # Adjust the same coverage for colour, tangent normals and roughness.
    duff=mix(duff,node('Constant',-2840,18210,r=1.),humus_weight,-2590,18140)
    duff=product(duff,bias(scale(sward_weight,-1.,-2830,18520),1.,-2600,18520),-2320,18170)
    litter_target=bias(scale(moss,.28,-2820,18960),.68,-2580,18960)
    organic_mix=mix(organic_mix,litter_target,humus_weight,-2310,18960)
    # Thin lenses of exposed brown duff between the darker humus deposits.
    floor_grain=clamp01(bias(plus(scale(grains,1.8,-3030,20650),scale(scattered,.94,-3030,20880),
                                    -2790,20710),.31,-2550,20710),-2320,20710)
    openings=product(product(patch,forest_floor,-2090,20540),floor_grain,-1880,20540)
    organic_mix=product(organic_mix,bias(scale(openings,-.79,-1660,20540),1.,-1450,20540),-1230,20540)
    organic_mix=product(organic_mix,bias(scale(sward_weight,-1.,-2560,19230),1.,-2330,19230),-2090,19020)

if glade:
    # Z is in cm relative to 2,000 m. Fade in below the village. Neither
    # tracks nor litter affect asphalt, snow, or untextured atlas borders.
    altitude=channel(world,'B',-5040,22200)
    low=clamp01(bias(scale(altitude,-1./14200.,-4780,22200),-.128,-4560,22200),-4310,22200)
    near=product(inside,bias(scale(cover_fade,-1.,-4930,22500),1.,-4700,22500),-4450,22500)
    valley_soil=product(product(near,low,-4030,22350),
                        clamp01(bias(scale(plus(paved,snow,-4360,22750),-2.,-4120,22750),
                                     1.,-3880,22750),-3650,22750),-3420,22350)

    # Compact soil is paler than the loose needles. Gate the gain with
    # exposed loam so that it falls off toward both shoulders.
    core=clamp01(bias(scale(worn,1.67,-3170,22200),-.41,-2930,22200),-2670,22200)
    dry_line=product(valley_soil,core,-2430,22200)

    # The coarse hillside mesh can report partly rocky ground on nearly
    # every slope. Retain the full rock faces and let loose matter collect
    # in depressions below them, without requiring canopy or a trail tile.
    exposed_face=clamp01(bias(scale(stone,-3.,-4770,23300),2.79,-4540,23300),-4310,23300)
    sparse=clamp01(bias(scale(plus(worn,contact,-4770,23700),-2.6,-4540,23700),1.,-4310,23700),-4080,23700)
    deep=clamp01(bias(scale(altitude,-1./26500.,-4780,23050),-1.10,-4550,23050),-4310,23050)
    foothill=product(valley_soil,bias(scale(deep,.78,-4050,23000),.22,-3820,23000),-3590,23000)
    bed=product(foothill,product(exposed_face,sparse,-3830,23400),-3340,23200)
    # 16 m drainage drives irregular 4 m moss cushions and needle patches.
    debris=plus(scale(grains,1.44,-5020,24100),scale(chips,1.18,-5020,24300),-4770,24100)
    pockets=plus(scale(damp,.56,-5030,24500),scale(moss,.62,-5030,24700),-4770,24600)
    hummocks=clamp01(bias(plus(debris,pockets,-4480,24300),.13,-4220,24300),-3970,24300)
    tuft_depth=product(hummocks,bias(scale(matting,.72,-3790,24600),.28,-3550,24600),-3310,24300)
    duff=mix(duff,bias(scale(tuft_depth,-.49,-3020,24400),.91,-2780,24400),bed,-2540,24300)
    organic_mix=mix(organic_mix,bias(scale(hummocks,-.55,-3030,23950),.84,-2780,23950),bed,-2540,23950)
    stone=product(stone,bias(scale(bed,-.47,-3030,23550),1.,-2780,23550),-2540,23550)
    # Shared albedo variation remains visible in indirect light. Dampen
    # the vivid green surround beneath opaque grass clumps in the valley.
    mottling=bias(scale(hummocks,1.03,-3050,24800),-.31,-2790,24800)
    floor_light=bias(product(bed,mottling,-2540,24800),1.,-2300,24800)
    matting=product(matting,bias(scale(bed,-.73,-3020,25100),1.,-2780,25100),-2540,25100)

def landscape_map(part,metres,index,normal):
    y=2300+index*400
    x=-2850 if normal else -3650
    tex=lib.load_asset(surface_path(landscape_folder+'/'+part+('_Normal' if normal else '_BaseColor')))
    if not tex: raise RuntimeError(part)
    if normal and not strata:
        tex.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property('srgb',False)
        tex.set_editor_property('flip_green_channel',False)
        lib.save_loaded_asset(tex,only_if_is_dirty=False)
    sample=node('TextureSample',x+290,y,texture=tex,
                sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,
                sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_NORMAL if normal else ue.MaterialSamplerType.SAMPLERTYPE_COLOR)
    link(scale(plane if part=='Asphalt' else relief_uv,.01/metres,x,y),sample,'UVs')
    return sample

for normal in (False,True):
    y=950 if normal else -530
    samples=[]
    for i,part in enumerate(('Packed','Powder','Groom','Rut')):
        tex=lib.load_asset(surface_path(snow_folder+'/'+part+('_Normal' if normal else '_BaseColor')))
        if not tex: raise RuntimeError(part)
        if normal and not detail:
            tex.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_NORMALMAP)
            tex.set_editor_property('srgb',False)
            tex.set_editor_property('flip_green_channel',True)
            lib.save_loaded_asset(tex,only_if_is_dirty=False)
        obj=node('TextureSample',-1350,y+i*315,texture=tex,sampler_type=(
            ue.MaterialSamplerType.SAMPLERTYPE_NORMAL if normal else ue.MaterialSamplerType.SAMPLERTYPE_COLOR))
        link(uv[i//2],obj,'UVs')
        if detail: obj.set_editor_property('sampler_source',ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
        samples.append(obj)
    field=mix(samples[0],samples[1],powder,-1000,y)
    tracks=mix(field,samples[2],groom,-800,y+280)
    layer=mix(tracks,samples[3],rut,-600,y+410)
    if traverse:
        # A second, world-aligned grain breaks the combed lines in the snow.
        tex=lib.load_asset(surface_path((folder+'/T_Firn' if strata else snow_folder+'/Packed')+('_Normal' if normal else '_BaseColor')))
        chip=node('TextureSample',-1270,y+1370,texture=tex,
                  sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,
                  sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_NORMAL if normal else ue.MaterialSamplerType.SAMPLERTYPE_COLOR)
        link(wheel if strata else scale(uv[0],2.,-1460,y+1370),chip,'UVs')
        strength=.68 if strata else (.34 if normal else .18)
        layer=mix(layer,chip,node('Constant',-850,y+1460,r=strength),-410,y+460)
        if strata:
            # The local track coordinates repeat away from the prepared area.
            # Use the original world-space powder there.
            track=clamp01(bias(scale(groom,1.42,-1670,y+1530),.14,-1470,y+1530),-1080,y+1580)
            layer=mix(field,layer,track,-180,y+1270)
        if normal:
            crisp=node('Multiply',-230,y+570)
            link(layer,crisp,'A')
            link(node('Constant3Vector',-530,y+935,constant=ue.LinearColor(1.85,1.85,1.,1.)),crisp,'B')
            layer=node('Normalize',-40,y+770)
            link(crisp,layer,'')
    if detail:
        soil=[]
        for i,part in enumerate(('Turf','Duff','Scree','Loam')):
            surface=soil_folder+'/'+part
            if strata and part in ('Loam','Scree'):
                surface=folder+('/T_Loam' if part=='Loam' else '/T_Shale')
            if valley and part in ('Turf','Duff'):
                surface=folder+('/T_Sward' if part=='Turf' else '/T_Duff')
            tex=lib.load_asset(surface_path(surface+('_Normal' if normal else '_BaseColor')))
            if not tex: raise RuntimeError(part)
            if normal and not vista:
                tex.set_editor_property('compression_settings',ue.TextureCompressionSettings.TC_NORMALMAP)
                tex.set_editor_property('srgb',False)
                tex.set_editor_property('flip_green_channel',False)
                lib.save_loaded_asset(tex,only_if_is_dirty=False)
            obj=node('TextureSample',-1250,y-3070+i*305,texture=tex,
                     sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS,
                     sampler_type=(ue.MaterialSamplerType.SAMPLERTYPE_NORMAL if normal else ue.MaterialSamplerType.SAMPLERTYPE_COLOR))
            link(wheel if i==3 else uv[0],obj,'UVs')
            soil.append(obj)
        if vista:
            # A second, larger scale removes the repeating four-metre gravel
            # motif on distant slopes. Preserve the fine rock on the ride line.
            outcrop=landscape_map('Alpine',52.,0,normal)
            field_map=landscape_map('Hummock',38.,1,normal)
            # Large colour variation suppresses recognisable distant repeats.
            # Preserve the original normals at riding distance.
            if not normal:
                outcrop=mix(outcrop,landscape_map('Alpine',261.,3,False),
                            node('Constant',-1940,-3140,r=.39),-1600,-3040)
                field_map=mix(field_map,landscape_map('Hummock',167.,4,False),
                              node('Constant',-1940,-3510,r=.46),-1600,-3370)
            if valley and not normal:
                field_map=pigment(field_map,(.60,.80,1.14),-1410,y-3650)
                soil[3]=pigment(soil[3],(.90,.98,1.07),-945,y-1980)
                if daylight:
                    # The packed mineral core dries lighter than adjacent humus.
                    # Apply before mixing asphalt, shoulders and snow over dirt.
                    powder=bias(scale(forest_floor,.26,-1390,y-1680),1.23,-1160,y-1680)
                    soil[3]=product(soil[3],powder,-720,y-1980)
                    if glade:
                        # Compress the lift on the lightest mineral grains.
                        red=channel(soil[3],'R',-2160,22200)
                        gain=clamp01(bias(scale(red,-.93,-1910,22200),1.15,-1670,22200),-1440,22200)
                        lighten=scale(product(dry_line,gain,-1210,22200),.245,-990,22200)
                        soil[3]=product(soil[3],bias(lighten,1.,-760,22200),-520,22200)
            soil[0]=mix(soil[0],field_map,node('Constant',-1650,y-3040,r=.22 if valley else .58),-980,y-3070)
            if habitat and not normal:
                soil[0]=mix(soil[0],pigment(soil[0],(.83,1.24,.85),-1740,18510),sward_weight,-1480,18510)
            soil[2]=mix(soil[2],outcrop,macro if strata else node('Constant',-1650,y-2550,r=.65),-980,y-2510)
        understory=mix(soil[0],soil[1],duff,-870,y-2880)
        if banks:
            litter_layer=humus_map('Normal' if normal else 'BaseColor',
                ue.MaterialSamplerType.SAMPLERTYPE_NORMAL if normal else ue.MaterialSamplerType.SAMPLERTYPE_COLOR,
                -1420,16750+y)
            understory=mix(understory,litter_layer,scale(organic_mix,.72 if normal else .9,-1110,16700+y),-770,16750+y)
        bank=mix(understory,soil[2],stone,-620,y-2650)
        if glade and not normal:
            bank=product(bank,floor_light,-2050,24800)
        if valley and not normal:
            # A single nonrepeating cover field aligned to the same DEM as
            # the patch mesh. Keep the normal response at both distances.
            extent=node('Constant2Vector',-2010,8850,r=-1./1411200.,g=-1./1058400.)
            uv_land=bias(product(plane,extent,-1730,8730),.5,-1550,8730)
            cover=node('TextureSample',-1280,8750,texture=lib.load_asset(surface_path(folder+'/T_Valley_BaseColor')),
                       sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS)
            link(uv_land,cover,'UVs')
            bank=mix(bank,cover,scale(beyond,.90,-690,7460),-370,y-2880)
        line=mix(bank,soil[3],worn,-400,y-2460)
        if vista:
            road=landscape_map('Asphalt',5.,2,normal)
            line=mix(line,road,paved,-200,y-1850)
        if normal:
            final_normal=mix(line,layer,snow,-75,y-120)
            if daylight:
                ridge=weather_map('Normal',ue.MaterialSamplerType.SAMPLERTYPE_NORMAL,10880)
                delta=pigment(ridge,(1.35,1.35,0.),-2970,10900)
                combined=plus(final_normal,product(delta,grain_weight,-1840,10830),-1510,10890)
                if outcrop_pass:
                    micro=pigment(weathered,(1.52,1.52,0.),-2710,12840)
                    combined=plus(combined,product(micro,clear,-1850,12800),-1450,12600)
                final_normal=node('Normalize',-1210,10890)
                link(combined,final_normal,'')
            output(final_normal,'NORMAL')
        else:
            ice=node('Multiply',-310,y+420,const_b=.53 if valley else .66)
            link(layer,ice,'A')
            rock=mix(line,ice,snow,-70,y-540)
            diffuse=node('Multiply',170,y-340)
            link(rock,diffuse,'A')
            link(value,diffuse,'B')
            if landform:
                # One continuous georeferenced value field across all procedural sections.
                unit=node('Multiply',-2150,3950)
                link(plane,unit,'A')
                link(node('Constant2Vector',-2410,4160,r=-1./1411200.,g=-1./1058400.),unit,'B')
                coord=node('Add',-1860,3950,const_b=.5)
                link(unit,coord,'A')
                sheet_name='/T_RidgeBasin_BaseColor' if strata else ('/T_Basin_BaseColor' if traverse else '/TerrainTint_BaseColor')
                sheet=node('TextureSample',-1630,3960,texture=lib.load_asset(surface_path(folder+sheet_name)),
                           sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS)
                link(coord,sheet,'UVs')
                mod=node('Multiply',430,-290)
                link(diffuse,mod,'A')
                link(scale(sheet,2.28 if traverse else 2.1,-1190,3960),mod,'B')
                # The regional tint describes the vegetation and rock, not the asphalt.
                mask=node('Max',110,3820)
                link(paved,mask,'A')
                link(worn,mask,'B')
                diffuse=mix(mod,diffuse,mask,670,-270)
                if strata:
                    diffuse=product(diffuse,bias(scale(hollow,-.24,610,2720),1.,810,2720),930,-270)
                if grove:
                    diffuse=product(diffuse,lighting,1170,-270)
                if valley:
                    # Limit double darkening from the regional colour multiplier
                    # and the new cover texture on the far side of the valley.
                    balanced=product(product(rock,lighting,1230,-1340),value,1450,-1340)
                    diffuse=mix(diffuse,balanced,scale(beyond,.66,1270,-960),1510,-390)
                    # A little skylight under conifers keeps the dirt line visible
                    # in the unlit parts of both views. Keep the contact shadows.
                    wood=product(forest_floor,bias(scale(snow,-1.,1130,850),1.,1350,850),1570,780)
                    local=product(wood,bias(scale(cover_fade,-1.,1200,1100),1.,1430,1120),1820,920)
                    bounce=product(product(rock,depth,1730,440),local,2020,500)
                    if glade:
                        # The steep, shaded understorey gets a small warm
                        # diffuse fill, preserving the contact term above.
                        bounce=mix(bounce,pigment(bounce,(1.57,1.29,1.05),2320,920),bed,2650,650)
                    output(pigment(bounce,(.059,.067,.076),2340,520),'EMISSIVE_COLOR')
                if daylight:
                    speckle=mix(grains,drift,snow,2150,-1540)
                    shading=bias(product(speckle,grain_weight,2400,-1480),1.,2630,-1480)
                    dampness=product(damp,bias(scale(snow,-.85,2090,-1200),1.,2330,-1190),2590,-1170)
                    mineral_tint=bias(scale(dampness,-.28,2790,-1160),1.,2990,-1160)
                    diffuse=product(diffuse,product(shading,mineral_tint,3250,-1250),3460,-550)
                    if habitat:
                        turf=product(matting,local,3130,1760)
                        diffuse=mix(diffuse,pigment(diffuse,(1.6,2.18,1.26),3340,1930),turf,3590,1750)
                    if outcrop_pass:
                        diffuse=product(diffuse,clamp01(scale(detail_luma,.65,3400,-1750),3620,-1750),3700,-1490)
                        diffuse=scale(diffuse,1./.65,3920,-1460)
                    # Cool compacted snow and keep the crest visible against the sky.
                    diffuse=mix(diffuse,pigment(diffuse,(.79,.88,1.02),3670,-970),snow,3890,-460)
            output(diffuse,'BASE_COLOR')
    elif normal:
        flat=node('Constant3Vector',-610,y,constant=ue.LinearColor(0,0,1,1))
        output(mix(flat,layer,snow,-360,y+150),'NORMAL')
    else:
        tint=node('VertexColor',-600,y-200)
        snow_tint=node('Multiply',-390,y+225,const_b=1.30)
        link(layer,snow_tint,'A')
        mod=node('Multiply',-210,y+160)
        link(tint,mod,'A')
        link(snow_tint,mod,'B')
        output(mix(tint,mod,snow,-140,y-90),'BASE_COLOR')
if daylight:
    wear=plus(scale(worn,-.12,2540,1350),scale(paved,-.16,2540,1520),2790,1420)
    soil_r=plus(bias(scale(damp,-.24,2330,1760),.94,2540,1760),wear,3020,1490)
    if outcrop_pass:
        rough=scale(bias(grit_r,-.48,2430,2710),-.34,2650,2650)
        soil_r=plus(soil_r,product(rough,clear,2830,2680),3150,2530)
    if banks:
        soil_r=mix(soil_r,channel(organic,'B',2200,3050),product(organic_mix,wild,2470,3100),3100,3100)
    firn_r=plus(bias(scale(groom,-.28,2340,2050),.8,2580,2050),scale(drift,.28,2590,2230),2910,2100)
    output(clamp01(mix(soil_r,firn_r,snow,3280,1700),3520,1670),'ROUGHNESS')
    output(node('Constant',3500,1940,r=.24),'SPECULAR')
elif strata:
    output(bias(scale(product(groom,snow,150,350),-.34,400,350),.91,650,350),'ROUGHNESS')
else:
    output(node('Constant',-150,320,r=.86),'ROUGHNESS')
graph.recompile_material(mat)
if strata:
    if not lib.save_loaded_asset(mat,only_if_is_dirty=False): raise RuntimeError(path)
else:
    lib.save_directory(folder,only_if_is_dirty=False)
ue.log("Alpes snow material ready")
if glade:
    ue.log('Alpes Glade terrain ready')
elif habitat:
    ue.log('Alpes Habitat terrain ready')
elif terrain_only:
    ue.log('Alpes Daylight terrain only')
elif daylight:
    import runpy
    script=Path(ue.Paths.project_dir()).resolve()/'Scripts/Import/import_alpes_crags.py'
    build_rock=runpy.run_path(str(script))['build_rock']
    choices=['K07','K08','K09','J07','J08']
    for key in choices:
        build_rock(key,massif=key.startswith('K'),daylight=True,outcrop=outcrop_pass)
    ue.log('Alpes Daylight terrain ready')
elif valley:
    import runpy
    script=Path(ue.Paths.project_dir()).resolve()/'Scripts/Import/import_alpes_verge.py'
    runpy.run_path(str(script))['main'](valley=True)
    ue.log('Alpes Valley surfaces ready')
if grove and not valley:
    for component in ('canopy','crags','verge'):
        script=Path(ue.Paths.project_dir()).resolve()/'Scripts/Import'/f'import_alpes_{component}.py'
        exec(compile(script.read_text(encoding='utf-8-sig'),str(script),'exec'),
             {'__name__':'__main__','__file__':str(script)})
        ue.log('Alpes Grove imported '+component)
