"""Rebuild the Alpes tree materials in place using their original RGBA atlases."""
import unreal as ue


def build_canopy(mat, texture, species):
    graph = ue.MaterialEditingLibrary
    graph.delete_all_material_expressions(mat)
    mat.set_editor_property('two_sided', True)
    mat.set_editor_property('used_with_instanced_static_meshes', True)
    mat.set_editor_property('blend_mode', ue.BlendMode.BLEND_MASKED)
    clip = .49 if species.startswith('H') else .44 if species == 'K03' else .47
    mat.set_editor_property('opacity_mask_clip_value', clip)

    def node(kind, x, y, **properties):
        obj = graph.create_material_expression(mat, getattr(ue, 'MaterialExpression' + kind), x, y)
        for field, value in properties.items():
            obj.set_editor_property(field, value)
        return obj

    def connect(src, dest, pin, channel=''):
        if not graph.connect_material_expressions(src, channel, dest, pin):
            raise RuntimeError(f'{species}: {src} to {pin}')

    def output(src, name, channel=''):
        prop = getattr(ue.MaterialProperty, 'MP_' + name)
        if not graph.connect_material_property(src, channel, prop):
            raise RuntimeError(f'{species}: {name}')

    def binary(kind, a, b, x, y, channel=''):
        op = node(kind, x, y)
        connect(a, op, 'A', channel)
        if isinstance(b, float):
            op.set_editor_property('const_b', b)
        else:
            connect(b, op, 'B')
        return op

    def lerp(a, b, t, x, y):
        op = binary('LinearInterpolate', a, b, x, y)
        connect(t, op, 'Alpha')
        return op

    def vector(rgb, x, y):
        return node('Constant3Vector', x, y, constant=ue.LinearColor(*rgb, 1.))

    # In both LODs bark ends at U=.375. The four foliage rectangles
    # have their stems at the bottom of each half-height row.
    uv = node('TextureCoordinate', -2350, 0)
    u = node('ComponentMask', -2160, 0, r=True, g=False, b=False, a=False)
    v = node('ComponentMask', -2160, 200, r=False, g=True, b=False, a=False)
    connect(uv, u, '')
    connect(uv, v, '')
    leaf = node('Saturate', -1570, 0)
    connect(binary('Multiply', binary('Add', u, -.375, -1970, 0), 192., -1780, 0), leaf, '')
    row = node('Frac', -1760, 200)
    connect(binary('Multiply', v, 2., -1970, 200), row, '')
    tip = node('OneMinus', -1570, 200)
    connect(row, tip, '')
    atlas = node('TextureSample', -940, -550, texture=texture)
    output(atlas, 'OPACITY_MASK', 'A')

    # Stable per-instance variation shared by both eyes and the two LODs.
    # The warm end of the gradient principally affects the growing tips.
    evergreen = species in ('K01', 'H03')
    deep, young = ((.75, .77, .91), (1.16, 1.03, .73)) if evergreen else (
        (.63, .67, .80), (1.04, .86, .66))
    seed = node('PerInstanceRandom', -1770, -580)
    tint = lerp(vector(deep, -1760, -1000), vector(young, -1760, -790), seed, -1510, -790)
    growth = lerp(vector((.78, .83, .82), -1510, -420),
                  vector((1.23, 1.13, 1.04), -1510, -220), tip, -1280, -290)
    canopy = binary('Multiply', tint, growth, -1050, -150)
    albedo = lerp(vector((.95, .95, .95), -1030, 60), canopy, leaf, -770, -100)
    raw = binary('Multiply', atlas, albedo, -690, -455, 'RGB')
    grey = node('DotProduct', -475, -640)
    connect(raw, grey, 'A')
    connect(vector((.213, .715, .072), -730, -720), grey, 'B')
    colour = lerp(raw, grey, binary('Multiply', leaf, .20, -590, -140), -305, -310)
    output(colour, 'BASE_COLOR')

    # A diffuse floor for shadowed needles and a modest extra contribution
    # through the back of the leaf. Do not lift the trunk with this term.
    face = node('TwoSidedSign', -1510, 540)
    back = binary('Multiply', face, -.022, -1300, 535)
    light = binary('Add', back, .078 if evergreen else .039, -1080, 535)
    ends = binary('Multiply', tip, .092 if evergreen else .046, -1060, 300)
    foliage = binary('Add', light, ends, -810, 450)
    masked = binary('Multiply', foliage, leaf, -600, 460)
    floor = binary('Add', masked, .038, -425, 455)
    output(binary('Multiply', colour, floor, -180, 220), 'EMISSIVE_COLOR')
    output(node('Constant', -210, 500, r=.91), 'ROUGHNESS')
    output(node('Constant', -210, 655, r=.10), 'SPECULAR')
    graph.recompile_material(mat)


def import_canopy():
    lib = ue.EditorAssetLibrary
    targets = []
    for tag in ('K01', 'K02', 'H03', 'H04', 'K03'):
        name = tag + ('Brush' if tag == 'K03' else 'Tree')
        path = f'/Game/RidgeRide/Environment/Field/{tag}/{name}'
        mat = lib.load_asset(path)
        tex = lib.load_asset(path + '_BaseColor')
        if not isinstance(mat, ue.Material) or not isinstance(tex, ue.Texture2D):
            raise RuntimeError(f'Missing canopy material or atlas at {path}')
        targets.append((mat, tex, tag))
    for args in targets:
        build_canopy(*args)
    for mat, _, _ in targets:
        if not lib.save_loaded_asset(mat, only_if_is_dirty=False):
            raise RuntimeError(mat.get_path_name())
    ue.log('Alpes canopy ready: ' + ', '.join(item[2] for item in targets))


if __name__ == '__main__':
    import_canopy()
