"""Alpes scenery pass. Exposed rock and the soil caught between windfall roots."""
import unreal as ue
import runpy
from pathlib import Path

surface_path = runpy.run_path(str(Path(ue.Paths.project_dir()).resolve() / "Scripts/Import/environment_paths.py"))["surface_path"]


def build_rock(code, massif=False, daylight=False, outcrop=False):
    graph = ue.MaterialEditingLibrary
    library = ue.EditorAssetLibrary
    folder = '/Game/RidgeRide/Environment/Field/'
    path = folder+code+'/'
    roots = code=='A02'
    mat = library.load_asset(path+('Loam' if roots else 'M_'+code))
    if not isinstance(mat, ue.Material):
        raise RuntimeError('Expected an editable rock material for '+code)
    graph.delete_all_material_expressions(mat)
    mat.set_editor_property('used_with_instanced_static_meshes', True)

    def node(kind, x, y, **properties):
        item = graph.create_material_expression(mat, getattr(ue, 'MaterialExpression'+kind), x, y)
        for key, value in properties.items():
            item.set_editor_property(key, value)
        return item

    def link(src, dst, pin, channel=''):
        if not graph.connect_material_expressions(src, channel, dst, pin):
            raise RuntimeError(f'{code} {src} -> {dst}.{pin}')

    def output(src, name, channel=''):
        pin = getattr(ue.MaterialProperty, 'MP_'+name)
        if not graph.connect_material_property(src, channel, pin):
            raise RuntimeError(f'{code} {name}')

    def op(kind, a, b, x, y):
        result = node(kind, x, y)
        link(a, result, 'A')
        if isinstance(b, (int, float)):
            result.set_editor_property('const_b', float(b))
        else:
            link(b, result, 'B')
        return result

    def mul(a, b, x, y):
        return op('Multiply', a, b, x, y)

    def add(a, b, x, y):
        return op('Add', a, b, x, y)

    def mix(a, b, t, x, y):
        obj = op('LinearInterpolate', a, b, x, y)
        link(t, obj, 'Alpha')
        return obj

    def rgb(r, g, b, x, y):
        return node('Constant3Vector', x, y, constant=ue.LinearColor(r,g,b,1.))

    def sat(a, x, y):
        p = node('Saturate', x, y)
        link(a, p, '')
        return p

    def channels(a, pattern, x, y):
        p = node('ComponentMask', x, y, r='r' in pattern, g='g' in pattern,
                 b='b' in pattern, a=False)
        link(a, p, '')
        return p

    def sample(asset, uv, x, y, vertex=False):
        tex = library.load_asset(surface_path(asset))
        if not tex:
            raise RuntimeError(asset)
        kind = tex.get_editor_property('compression_settings')
        if kind == ue.TextureCompressionSettings.TC_NORMALMAP:
            sampler = ue.MaterialSamplerType.SAMPLERTYPE_NORMAL
        elif kind == ue.TextureCompressionSettings.TC_MASKS:
            sampler = ue.MaterialSamplerType.SAMPLERTYPE_MASKS
        elif tex.get_editor_property('srgb'):
            sampler = ue.MaterialSamplerType.SAMPLERTYPE_COLOR
        else:
            sampler = ue.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR
        p = node('TextureSample', x, y, texture=tex, sampler_type=sampler,
                 sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
        if vertex:
            p.set_editor_property('mip_value_mode',ue.TextureMipValueMode.TMVM_MIP_LEVEL)
            p.set_editor_property('const_mip_value',5)
        link(uv, p, 'UVs')
        return p

    asset = path+('Loam' if roots else 'T_'+code)
    uv = node('TextureCoordinate', -2550, -1000, coordinate_index=0)
    original = sample(asset+('_Massif' if massif else '_BaseColor'), uv, -2200, -1000)
    world = node('WorldPosition', -3100, 480)
    local_id = node('PerInstanceRandom', -2180, -1460)
    # Oblique projection keeps beds visible on vertical rock and varies the
    # same stone across differently oriented, repeated instances.
    far = code.startswith('K') or code in ('J07','J08')
    span = 91000. if far else (1050. if code=='J09' else 450.)
    plane = channels(world,'rg',-2870,270)
    height = channels(world,'b',-2870,560)
    slant = node('Constant2Vector',-2850,765,r=.32,g=1.47)
    projected = add(plane,mul(height,slant,-2630,580),-2430,290)
    coords = mul(projected,1./span,-2190,280)
    rock_sheet = '/Game/RidgeRide/Maps/Alpes/Field/Traverse/T_Loam_BaseColor' if roots else folder+'H05/Alpine_BaseColor'
    stone = sample(rock_sheet,coords,-1940,225)
    band = channels(stone,'g',-1660,260)

    if far:
        # Preserve the DEM-derived glaciers. Darker seams break up the
        # smooth unshadowed flanks, and gently inclined ledges retain snow.
        up = channels(node('PixelNormalWS',-1960,840),'b',-1660,845)
        ice = channels(original,'b',-1670,-720)
        frost = sat(mul(add(ice,-.19,-1450,-750),3.9,-1250,-750),-1050,-750)
        exposure = sat(mul(add(up,-.48,-1450,800),2.4,-1250,800),-1060,800)
        snow = mul(frost,exposure,-850,770)
        tone = add(mul(band,1.48,-1430,255),.66,-1150,255)
        dark = mul(tone,add(mul(up,.32,-1240,1060),.62,-1030,1060),-800,240)
        variation = add(mul(local_id,.17,-1600,-1440),.88,-1360,-1440)
        dry = mul(mul(original,variation,-1080,-1220),dark,-530,-720)
        glaze = mul(original,rgb(1.03,1.065,1.095,-920,-280),-540,-250)
        crag = mix(dry,glaze,snow,-260,-620)
        if massif:
            crag = mul(crag,rgb(.84,.92,1.04,-240,-985),0,-625)
        if daylight:
            # Weathered exposed faces have cooler slate in the joints.
            # Derive the frost from the unaltered atlas, before the tint.
            joint = sample('/Game/RidgeRide/Maps/Alpes/Field/Traverse/T_Weather_Masks',mul(coords,3.73,-1710,1880),-1460,1870)
            stone_mix = add(mul(channels(joint,'r',-1180,1820),.63,-955,1830),.62,-721,1860)
            cooled = mul(mul(crag,stone_mix,245,-830),rgb(.71,.84,1.06,240,-1120),465,-745)
            crag = mix(cooled,crag,snow,690,-725)
        if outcrop:
            # Valleys, fault lines and bedding use different projections.
            # The plate breaks run down the wall, while rusty sediment bands
            # follow inclined contours and wrap over the projecting spurs.
            seam_map = '/Game/RidgeRide/Maps/Alpes/Field/Traverse/T_Fissure_Masks'
            extent = 135000. if massif else 85000.
            fault_plane = add(plane,mul(height,node('Constant2Vector',-2620,2530,
                              r=-.14,g=.28),-2350,2440),-2130,2350)
            faults = sample(seam_map,mul(fault_plane,1./extent,-1880,2350),-1640,2350)
            # World Z varies most rapidly on the cliff. Compress XY there
            # to lengthen the discontinuous bands along the contours.
            tilted = mul(plane,node('Constant2Vector',-2650,3080,r=.38,g=.11),-2390,2980)
            beds = add(tilted,mul(height,node('Constant2Vector',-2600,3310,
                       r=.033,g=1.),-2350,3200),-2120,3050)
            layer = sample(seam_map,mul(beds,2.63/extent,-1880,3050),-1640,3050)
            slots = channels(faults,'r',-1370,2280)
            gullies = channels(faults,'b',-1370,2470)
            chips = channels(layer,'g',-1370,2920)
            oxide = channels(layer,'b',-1370,3120)
            ledge = sat(add(mul(oxide,4.8,-1150,3060),-1.9,-930,3060),-710,3060)
            shade = add(mul(chips,.76,-1130,2800),.61,-870,2790)
            occlusion = add(mul(slots,-.67,-1120,2230),1.,-890,2230)
            cut = mul(shade,occlusion,-480,2340)
            # Undo some of the blue daylight cast on bare limestone. Keep
            # forested lower flanks greener, preserving their baked relief.
            warm = rgb(1.61,1.24,.89,100,2810)
            slate = rgb(1.02,1.01,1.05,100,2600)
            rock_tint = mix(slate,warm,ledge,380,2630)
            woodland = rgb(.78,1.12,.62,210,3260)
            # World origin is 2000 m ASL. Catchment variation shifts the
            # local tree line by up to 220 m. Exclude exposed steep faces.
            treeline = add(mul(gullies,.88,-740,3540),.21,-520,3540)
            lower = sat(add(mul(height,-1./50000.,-540,3780),treeline,-280,3620),-50,3580)
            planted = mul(lower,exposure,240,3570)
            lithology = mix(rock_tint,woodland,planted,700,3020)
            bare = mul(mul(crag,lithology,960,2500),cut,1190,2210)
            # Leave glacial tongues intact; cracks disappear under snow.
            crag = mix(bare,crag,snow,1410,1810)
            output(mix(occlusion,node('Constant',920,3320,r=1.),snow,1300,3140),
                   'AMBIENT_OCCLUSION')
            roughness = add(mul(oxide,.18,1020,3760),.75,1240,3760)
        else:
            roughness = node('Constant',-260,-60,r=.88)
        output(crag,'BASE_COLOR')
        output(roughness,'ROUGHNESS')
        # Broad, bounded vertical shifts only on the three decorative meshes
        # beyond the outer DEM. Never displace any ride-side instance.
        coarse = sample(rock_sheet,coords,-1920,1390,vertex=True)
        face = channels(coarse,'g',-1630,1440)
        relief = mul(add(face,-.17,-1380,1440),5.,-1160,1440)
        peak = add(sat(add(relief,.5,-940,1440),-730,1440),-.5,-525,1440)
        output(mul(peak,rgb(0.,0.,2400.,-490,1600),-200,1440),'WORLD_POSITION_OFFSET')
    else:
        # Use the original pore relief and ambient occlusion. Match the
        # weathered stone to the darker shale under the same directional sun.
        normal = sample(asset+'_Normal',uv,-2330,-1900)
        orm = sample(asset+'_ORM',uv,-1700,-1940)
        output(normal,'NORMAL')
        output(orm,'AMBIENT_OCCLUSION','R')
        output(orm,'ROUGHNESS','G')
        if roots:
            # Keep the UV-mapped clods, with cool mineral colour and dry
            # flecks picked up from the same soil used on the forest line.
            earth = mul(original,rgb(.69,1.06,1.26,-1080,-540),-870,-910)
            dust = mul(stone,rgb(.45,.53,.55,-1240,60),-1010,0)
            surface = mix(earth,dust,add(mul(local_id,.16,-1110,-1290),.19,-780,-1270),-550,-725)
            output(mul(surface,.053,-315,150),'EMISSIVE_COLOR')
        else:
            shade = add(mul(local_id,.23,-1640,-1280),.40 if code=='G02' else .57,-1390,-1280)
            weathering = add(mul(band,1.62,-1340,230),.69,-1110,230)
            surface = mul(mul(original,shade,-870,-890),weathering,-540,-650)
        output(surface,'BASE_COLOR')
    output(node('Constant',-220,390,r=.14),'SPECULAR')
    graph.recompile_material(mat)
    for _ in range(3):
        if library.save_loaded_asset(mat,only_if_is_dirty=False):
            break
    else:
        raise RuntimeError('Could not save '+code)
    ue.log('Alpes rock material '+code+' ready')


if __name__ == '__main__':
    if ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'OutcropImport'):
        for rock_id in ('K07','K08','K09','J07','J08'):
            build_rock(rock_id,massif=rock_id.startswith('K'),daylight=True,outcrop=True)
        ue.log('Alpes Outcrop skyline ready')
    else:
        for rock_id in ('K07','K08','K09','J09','G02','A02'):
            build_rock(rock_id)
