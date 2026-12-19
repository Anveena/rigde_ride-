"""Alpes ground cover. Keep the original J01/J02/J03 atlas and LOD cutouts."""
import unreal as ue
import runpy
from pathlib import Path

surface_path = runpy.run_path(str(Path(ue.Paths.project_dir()).resolve() / "Scripts/Import/environment_paths.py"))["surface_path"]


def rebuild(mat, atlas, basin, kind, *, valley=False):
    graph = ue.MaterialEditingLibrary
    graph.delete_all_material_expressions(mat)
    mat.set_editor_property('blend_mode', ue.BlendMode.BLEND_MASKED)
    mat.set_editor_property('two_sided', True)
    mat.set_editor_property('used_with_instanced_static_meshes', True)
    mat.set_editor_property('opacity_mask_clip_value', .51 if kind == 'J01' else .46)

    def node(cls, x, y, **props):
        expr = graph.create_material_expression(mat, getattr(ue, 'MaterialExpression' + cls), x, y)
        for key, value in props.items():
            expr.set_editor_property(key, value)
        return expr

    def link(a, b, pin='', channel=''):
        if not graph.connect_material_expressions(a, channel, b, pin):
            raise RuntimeError(f'{kind} failed to connect {a} to {b} {pin}')

    def output(expr, name, channel=''):
        if not graph.connect_material_property(expr, channel, getattr(ue.MaterialProperty, 'MP_' + name)):
            raise RuntimeError(f'{kind} failed to connect {name}')

    def mul(a, b, x, y):
        expr = node('Multiply', x, y)
        link(a, expr, 'A')
        link(b, expr, 'B')
        return expr

    def remap(source, gain, offset, x, y, channel=''):
        scale = node('Multiply', x, y, const_b=gain)
        link(source, scale, 'A', channel)
        bias = node('Add', x+190, y, const_b=offset)
        link(scale, bias, 'A')
        return bias

    def clamp(a, x, y):
        expr = node('Saturate', x, y)
        link(a, expr)
        return expr

    def mix(a, b, factor, x, y):
        expr = node('LinearInterpolate', x, y)
        link(a, expr, 'A')
        link(b, expr, 'B')
        link(factor, expr, 'Alpha')
        return expr

    def colour(rgb, x, y):
        return node('Constant3Vector', x, y, constant=ue.LinearColor(*rgb, 1.))

    # Reuse the same georeferenced field as M_Traverse, once per pixel.
    # Green denotes exposed pasture at ~.5, closed woodland at ~.18.
    plane = node('ComponentMask', -3080, -770, r=True, g=True, b=False, a=False)
    link(node('WorldPosition', -3310, -770), plane)
    extent = node('Constant2Vector', -3080, -570, r=-1./1411200., g=-1./1058400.)
    coord = node('Add', -2640, -770, const_b=.5)
    link(mul(plane, extent, -2850, -770), coord, 'A')
    cover = node('TextureSample', -2440, -770, texture=basin,
                 sampler_source=ue.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS)
    link(coord, cover, 'UVs')
    exposure = remap(cover, 2.95, -.53, -2110, -770, 'G')
    # A small stable tuft-to-tuft variation breaks up repeated patches.
    random = node('PerInstanceRandom', -2300, -400)
    shift = remap(random, .38, -.19, -2110, -400)
    zone = node('Add', -1680, -690)
    link(exposure, zone, 'A')
    link(shift, zone, 'B')
    dry = clamp(zone, -1480, -690)
    moist, sun, fill = {
        'J01': ((.68, .78, .75), (.99, .88, .66), .122),
        'J02': ((.68, .74, .78), (.95, .86, .71), .065),
        'J03': ((.64, .71, .78), (.89, .84, .73), .032),
    }[kind]
    if valley:
        moist,sun,fill={
            'J01': ((.48,.66,.88),(.70,.80,.89),.102),
            'J02': ((.46,.67,.86),(.64,.77,.86),.069),
            'J03': ((.72,.78,.81),(.90,.86,.79),.056),
        }[kind]
    tint = mix(colour(moist, -1490, -1200), colour(sun, -1490, -954), dry, -1210, -1050)
    atlas_node = node('TextureSample', -1210, -330, texture=atlas)
    output(atlas_node, 'OPACITY_MASK', 'A')
    if kind != 'J03':
        # wild_groundcover.spray puts tips near V=0 and roots near V=1
        # inside each of the four atlas quadrants. Keep litter independent.
        uv = node('TextureCoordinate', -2870, 160, coordinate_index=0)
        v = node('ComponentMask', -2660, 160, r=False, g=True, b=False, a=False)
        link(uv, v)
        row = node('Multiply', -2460, 160, const_b=2.)
        link(v, row, 'A')
        base = node('Frac', -2260, 160)
        link(row, base)
        root_weight = mul(base, base, -2050, 160)
        stem_light = remap(root_weight, -.34, 1.08, -1810, 160)
        if kind == 'J02':
            # Stem strip ends at U=.036, foliage starts at U=.0525.
            u = node('ComponentMask', -2660, 430, r=True, g=False, b=False, a=False)
            link(uv, u)
            leaves = clamp(remap(u, 64., -2.31, -2440, 430), -2030, 430)
            tint = mix(colour((.79, .76, .72), -1210, -1390), tint, leaves, -970, -1140)
        tint = mul(tint, stem_light, -705, -765)
    diffuse = mul(atlas_node, tint, -480, -540)
    output(diffuse, 'BASE_COLOR')
    bounce = node('Multiply', -230, -265, const_b=fill)
    link(diffuse, bounce, 'A')
    output(bounce, 'EMISSIVE_COLOR')
    output(remap(dry, .11, .823, -615, 10), 'ROUGHNESS')
    output(node('Constant', -221, 249, r=.09), 'SPECULAR')
    graph.recompile_material(mat)
    # Another editor may briefly hold a read handle during asset discovery.
    for _ in range(3):
        if ue.EditorAssetLibrary.save_loaded_asset(mat, only_if_is_dirty=False):
            break
    else:
        raise RuntimeError(f'Cannot save {mat.get_path_name()}')
    ue.log(f'Alpes verge {kind} ready')


def main(valley=False):
    def load(path):
        asset = ue.EditorAssetLibrary.load_asset(surface_path(('/Game/RidgeRide/Maps/Alpes/Field/' if path.startswith('Traverse/') else '/Game/RidgeRide/Environment/Field/') + path))
        if not asset:
            raise RuntimeError('Missing Alpes asset ' + path)
        return asset

    basin = load('Traverse/T_RidgeBasin_BaseColor')
    jobs = [(load(path), load(f'{key}/T_{key}_Foliage' if valley else f'{key}/{key}Mat_BaseColor'), key) for key, path in (
        ('J01', 'Traverse/M_TraverseGrass'), ('J02', 'J02/J02Mat'), ('J03', 'J03/J03Mat'))]
    for mat, tex, key in jobs:
        rebuild(mat, tex, basin, key, valley=valley)


if __name__ == '__main__':
    main(valley=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'ValleyImport'))
