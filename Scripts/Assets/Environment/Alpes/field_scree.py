"""Generate Alpes G01/G02 in glTF metres, +Y up. Run from project root."""
from io import BytesIO
import json
import struct

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates, gaussian_filter
from scipy.spatial import ConvexHull
from mesh import WORK, gltf, tangent_frame, unit


def slate(rng, size):
    """Periodic, warped lamination with fine calcite seams and oxide patches."""
    y, x = np.indices((size, size), dtype=np.float32) / size

    def noise(cells, stretch=1, u=x, v=y):
        grid = rng.standard_normal((int(cells*stretch), cells)).astype('f')
        return map_coordinates(grid, (v*grid.shape[0], u*cells), mode='grid-wrap', order=1)

    warp = noise(4)*.008 + noise(11)*.004 + noise(37)*.0015
    bed = y + warp + .014*np.sin(x*2*np.pi)
    fracture = .65*noise(18, 5, x, bed) + .45*noise(40, 6, x, bed)
    rock = .75*noise(6) + .5*noise(18) + .4*noise(68)
    dust = noise(180) + .55*noise(350) + .32*rng.standard_normal(x.shape)
    iron = np.tanh(.95*noise(4) + .47*noise(23) + .23*dust)
    seams = np.exp(-np.square(noise(8, 2, x, bed)/.064))
    faults = np.maximum(0, -fracture-.56)
    split = np.exp(-np.square(noise(5, 1, x+warp*1.9, y)/.025))
    split *= np.clip(rock+.38, 0, 1)
    height = (rock*1.2 + .94*fracture + .25*dust - 1.2*faults +
              .31*seams - 1.48*split)
    height = gaussian_filter(height, .54, mode='wrap')
    dx = np.roll(height, 1, 1) - np.roll(height, -1, 1)
    dy = np.roll(height, 1, 0) - np.roll(height, -1, 0)
    normal = unit(np.stack([dx, dy, np.full_like(dx, 2.15)], axis=-1))
    tone = 13*rock + 9*fracture + 6.5*dust + 24*seams - 34*faults - 41*split
    albedo = [114, 110, 106] + tone[..., None] + iron[..., None]*[15, 5, -6]
    orm = np.stack([249 - 44*faults - 74*split, 211 + 12*iron - 25*seams + 6*dust,
                    np.zeros_like(y)], axis=-1)
    for arr in (albedo, (normal+1)*127.5, orm):
        buf = BytesIO()
        Image.fromarray(np.clip(arr, 0, 255).astype('uint8')).save(buf, format='PNG')
        yield buf.getvalue()


def block(rng, center, span, sides, yaw, pitch, bevel=False):
    """Angular plate with asymmetric chipped corners. Work in Z up."""
    angle = (np.arange(sides)+rng.uniform(-.22, .22, sides))*2*np.pi/sides
    xy = np.column_stack((np.cos(angle), np.sin(angle)))
    xy = np.sign(xy)*np.abs(xy)**(.53 if bevel else .84)
    xy *= rng.uniform(.77, 1.12, (sides, 1))
    rings = []
    for level, contraction in ((-.5, .88), (.14, 1.04), (.5, .82)) if bevel else ((-.5, 1), (.5, .75)):
        ring = xy*contraction + rng.uniform(-.12, .12, xy.shape)
        z = level + rng.uniform(-.14, .14, sides)
        rings.append(np.column_stack((ring, z)))
    p = np.vstack(rings)
    p = ((p - p.min(0))/np.ptp(p, axis=0)-.5)*span
    c, s = np.cos(yaw), np.sin(yaw)
    p[:, :2] = p[:, :2] @ np.array([[c, s], [-s, c]])
    p[:, 2] += p[:, 0]*pitch + p[:, 1]*rng.uniform(-.12, .12)
    hull = ConvexHull(p)
    tri = p[hull.simplices]
    a, b, c = tri.transpose(1, 0, 2)
    reverse = (np.cross(b-a, c-a)*hull.equations[:, :3]).sum(1) < 0
    tri[reverse] = tri[reverse, ::-1]
    return tri + center


def scree(rng):
    shapes = []
    for x, y, radius, z in [(-.11, .04, .22, .048), (.167, -.07, .147, .028),
                             (-.31, -.09, .12, .014), (.053, .125, .098, .033)]:
        shapes.append(block(rng, [x, y, z], [radius*2, radius*1.3, radius*.89],
                            7, rng.uniform(-.8, .8), rng.uniform(-.27, .31), True))
    for i in range(26):
        theta = 2.4*i
        r = (.32 + .68*np.sqrt(i/26))*rng.uniform(.86, 1.04)
        dx = rng.uniform(.055, .221)*(1.16-.46*r)
        shapes.append(block(rng, [.62*r*np.cos(theta), .395*r*np.sin(theta), .09*dx],
                            [dx, dx*rng.uniform(.42, .88), dx*rng.uniform(.29, .63)],
                            5 if i < 14 else 4, rng.uniform(-3, 3), rng.uniform(-.31, .34)))
    return shapes


def outcrop(rng):
    shapes = []
    # Stagger vertical joints, inset upper courses, carve shoulders asymmetrically.
    for k, (z, thick, extent, depth) in enumerate([
        (-.125, .62, 3.6, 1.65), (.24, .42, 3.44, 1.61), (.48, .23, 3.32, 1.76),
        (.68, .36, 3.11, 1.47), (.92, .26, 2.87, 1.36), (1.115, .285, 2.42, 1.17),
        (1.291, .174, 1.78, .89)
    ]):
        n = [3, 4, 3, 4, 3, 3, 2][k]
        joint = np.linspace(-extent/2, extent/2, n+1)
        joint[1:-1] += rng.uniform(-.24, .24, n-1)
        for a, b in zip(joint, joint[1:]):
            x = (a+b)/2 - .033*k
            y = rng.uniform(-.091, .102) + .026*k
            shapes.append(block(rng, [x, y, z+.133*x], [(b-a)*1.21, depth, thick*1.16],
                                9, rng.uniform(-.13, .13), .133, True))
    # Flakes projecting from tension cracks at the toe.
    for i in range(10):
        x = rng.uniform(-1.56, 1.56)
        side = -1 if i % 2 else 1
        shapes.append(block(rng, [x, side*rng.uniform(.62, .81), rng.uniform(.03, .21)],
                            [rng.uniform(.24, .68), .383, rng.uniform(.22, .47)],
                            6, rng.uniform(-.74, .74), rng.uniform(-.75, .43)))
    return shapes


def geometry(rng, shapes, extent, top, period):
    tris = np.concatenate(shapes)
    coords = tris.reshape(-1, 3)
    coords[:, :2] -= (coords.max(0)+coords.min(0))[:2]/2
    coords[:, :2] *= extent/np.ptp(coords[:, :2], axis=0)
    coords[:, 2] *= top/coords[:, 2].max()
    if top > 1:
        below = coords[:, 2] < 0
        coords[below, 2] *= -.42/coords[:, 2].min()
    a, b, c = tris.transpose(1, 0, 2)
    n = unit(np.cross(b-a, c-a))
    # Plate sides preserve the bedding direction. Broken top faces expose
    # separate minerals through the planar projection of their own fragment.
    face = np.abs(n).argmax(axis=1)
    axes = np.array([[1, 2], [0, 2], [0, 1]])[face]
    uv = np.take_along_axis(tris, axes[:, None, :], axis=2)/period
    uv[:, :, 1] *= -1
    for group, start in zip(shapes, np.cumsum([0]+[len(p) for p in shapes])):
        uv[start:start+len(group)] += rng.random(2)
    pos = gltf(coords)
    uv = uv.reshape(-1, 2)
    idx = np.arange(len(pos)).reshape(-1, 3)
    # Softly join nearly coplanar facets, keep sharp edges at the joints.
    normals = np.repeat(n, 3, axis=0)
    groups = {}
    for i, p in enumerate(coords):
        groups.setdefault(tuple(p), []).append(i)
    for group in groups.values():
        local = normals[group]
        normals[group] = unit(np.maximum(0, local@local.T-.69) @ local)
    normal = gltf(normals)
    tangents = tangent_frame(pos, uv, normal, idx, [])
    return pos, normal, tangents, uv, idx.ravel()


def write_asset(code, generator, limit, extent, top, period, size):
    rng = np.random.default_rng(8721 + int(code[-1]))
    name = 'SM_' + code
    attrs = {}
    material = {'name': 'M_' + code, 'normalTexture': {'index': 1},
                'occlusionTexture': {'index': 2},
                'pbrMetallicRoughness': {'baseColorTexture': {'index': 0},
                                         'metallicRoughnessTexture': {'index': 2}}}
    doc = dict(asset=dict(version='2.0', generator='Ridge Ride Alpes Scree'), scene=0,
               scenes=[dict(nodes=[0])], nodes=[dict(name=name, mesh=0)],
               meshes=[dict(name=name, primitives=[dict(attributes=attrs, indices=4, material=0)])],
               materials=[material], textures=[], images=[], bufferViews=[], accessors=[])
    data = bytearray()

    def view(buf, **kw):
        doc['bufferViews'].append(dict(buffer=0, byteLength=len(buf), byteOffset=len(data), **kw))
        data.extend(buf)
        data.extend(bytes(-len(data) % 4))
        return len(doc['bufferViews'])-1

    shapes = generator(rng)
    geom = geometry(rng, shapes, extent, top, period)
    count = len(geom[-1])//3
    assert count <= limit
    print(name, count, 'triangles, min', geom[0].min(0), 'max', geom[0].max(0))
    for i, (key, values) in enumerate(zip(('POSITION', 'NORMAL', 'TANGENT', 'TEXCOORD_0', None), geom)):
        arr = values.astype('<f4' if key else '<u2')
        assert np.isfinite(arr).all()
        if key:
            attrs[key] = i
        doc['accessors'].append(dict(bufferView=view(arr.tobytes(), target=34962 if key else 34963),
                                     componentType=5126 if key else 5123, count=len(arr),
                                     min=np.atleast_1d(arr.min(0)).tolist(), max=np.atleast_1d(arr.max(0)).tolist(),
                                     type=f'VEC{arr.shape[1]}' if key else 'SCALAR'))
    for i, (key, arr) in enumerate(zip(('BaseColor', 'Normal', 'ORM'), slate(rng, size))):
        doc['images'].append(dict(name=f'T_{code}_{key}', bufferView=view(arr), mimeType='image/png'))
        doc['textures'].append(dict(source=i))
    doc['buffers'] = [dict(byteLength=len(data))]
    body = json.dumps(doc, separators=(',', ':')).encode()
    body += b' '*(-len(body) % 4)
    output = WORK/code/'V01'/'Export'
    output.mkdir(exist_ok=True, parents=True)
    with (output/(name+'.glb')).open('wb') as f:
        f.write(struct.pack('<4sIII4s', b'glTF', 2, 28+len(body)+len(data), len(body), b'JSON'))
        f.write(body)
        f.write(struct.pack('<I4s', len(data), b'BIN'))
        f.write(data)


if __name__ == '__main__':
    write_asset('G01', scree, 550, (1.30, .85), .185, .41, 512)
    write_asset('G02', outcrop, 1400, (3.50, 1.80), 1.50, 1.32, 1024)
