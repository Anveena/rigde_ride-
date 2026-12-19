"""Build Alpes J07/J08 distant relief and J09 layered road cut as glTF 2.0.
Run with NumPy, SciPy and Pillow. Geometry in metres, glTF Y-up, X along crest.
"""
import json
import struct
from io import BytesIO

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from mesh import WORK, gltf, tangent_frame, unit
from field_scree import block, slate


def clip(x):
    return np.clip(x, 0., 1.)


def relief(rng, ice, width, depth, peak, bottom):
    """Generate the fine topography first. Sample the same terrain at the
    mesh vertices and during the slope, snow and vegetation texture bake.
    """
    h, w = 1024, 2048
    v, u = np.indices((h, w), dtype='f')
    u /= w-1
    v /= h-1

    def field(nx, ny, x=u, y=v):
        grid = rng.standard_normal((ny, nx), dtype='f')
        return map_coordinates(grid, (y*ny, x*nx), order=1, mode='grid-wrap')

    # Ordered subsidiary summits and hanging saddles, on a sinuous crest.
    knots = ([.0, .08, .16, .226, .262, .301, .36, .428, .483, .539, .602, .68, .745, .80, .865, .92, 1.]
             if ice else [.0, .095, .15, .243, .314, .379, .473, .542, .61, .693, .774, .813, .922, 1.])
    ratio = ([.07, .47, .62, .86, .73, .89, .57, .69, .95, .72, 1., .63, .76, .54, .66, .34, .12]
             if ice else [.14, .54, .64, .52, .75, .71, 1., .87, .66, .83, .59, .68, .37, .08])
    spine = (.49 + .083*np.sin(11*u+.74) + .032*np.sin(29*u)
             + .023*field(26, 1) + .012*field(52, 1))
    across = v - spine
    spread = np.abs(across)
    # Tributary gullies diverge off the main ridge. The broad relief is
    # preserved on both faces; horizontal bedding is cut by the drainage.
    a = (u + .052*across + .027*np.sin(13*u)*across +
         .026*field(9, 5)+.007*field(24, 16)+.002*field(72, 48))
    b = v + .016*field(15, 14)
    crest = np.interp(u+.014*field(14, 5), knots, ratio).astype('f')
    channel = field(19, 3, a, b)
    tributary = field(43, 7, a, b)
    stream = np.abs(channel+.29*tributary)
    gullies = np.exp(-3.2*stream) + .43*np.exp(-3.4*abs(tributary))*clip(1.24-stream)
    shoulder = .68*field(12, 4, a, b)+.41*field(28, 8, a, b)
    rough = 1. if ice else .65
    apron = clip(spread*5)*clip((.51-spread)*9)
    crest += rough*(.039*field(43, 6, a, b) + .023*field(96, 27, a, b))
    rock = (crest - spread*(1.57 if ice else 1.47)
            + rough*apron*(.22*shoulder - .18*gullies)
            + .028*field(47, 18, a, b) + .012*field(106, 45, a, b))
    edges = clip(np.minimum(np.minimum(u, 1-u)/.136, np.minimum(v, 1-v)/.214))
    # Bottom ring is flat and is closed by a reverse-wound base fan.
    z = bottom + edges**.73*(np.maximum(rock*peak, -.69*abs(bottom))-bottom)
    z += 6.5*edges*field(192, 98)+2.9*edges*field(486, 251)
    z = bottom + (z-bottom)*((peak-bottom)/(z.max()-bottom))

    # A folded metamorphic bedding plane projected through the height field.
    lamina = z/peak + u*.39 + .074*np.sin(13*u + v*1.4) + .009*field(52, 23)
    layers = field(46, 39, a, lamina)
    bands = field(120, 115, a, lamina)
    grit = field(784, 512)
    mineral = field(13, 9, a, b)
    veins = np.exp(-12*abs(layers+.35*bands-.48))
    dy, dx = np.gradient(gaussian_filter(z, 8.), depth/h, width/w)
    grade = np.hypot(dx, dy)
    smooth = gaussian_filter(z, 15.)
    hollow = clip((smooth-z)*.055)
    detail = field(126, 54, a, b)*.55+field(300, 180)*.26 + grit*.20
    recess = 19*hollow + 18*gullies + 10*clip((gaussian_filter(z, 2.)-z)*.22)
    value = 13*layers + 7*bands + 9*grit + 13*veins + 10*detail - recess
    tone = np.stack((value+12*mineral, value+4*mineral, value-7*mineral), axis=-1)
    stone = tone + np.array([104, 101, 98] if ice else [96, 93, 89], dtype='f')
    if ice:
        # Exposed cliffs and wind-scoured spines stay dark. Snow lingers
        # in leeward gullies at lower elevations than on exposed buttresses.
        altitude = (z/peak-.32) + .21*hollow + .15*gullies - .028*dy
        cover = clip(altitude*5.1 + .62*detail)
        support = 1.79-.32*grade+.33*detail+.59*hollow+.24*layers
        cover *= clip(support + .8*clip(z/peak-.71))
        snow = 8*detail + 3*grit - .74*recess + 6*mineral
        paint = snow[...,None] + np.array([208, 216, 221], dtype='f')
    else:
        cover = clip(1.69-.42*grade+.54*detail)*clip((.92-z/peak)*3+.38*mineral)
        leaf = 13*mineral+12*detail+6*grit-1.04*recess
        paint = np.stack((92+leaf+7*layers, 99+leaf, 57+.65*leaf), axis=-1)
    print('Snow' if ice else 'Grass', 'fraction above origin', round(float(cover[z>0].mean()), 3))
    pixels = np.clip(stone+(paint-stone)*cover[...,None], 12, 242).astype('uint8')
    buf = BytesIO()
    Image.fromarray(pixels).save(buf, format='PNG', compress_level=3)
    return z, buf.getvalue()


def massif(rng, ice, width, depth, peak, bottom):
    z, texture = relief(rng, ice, width, depth, peak, bottom)
    nx, ny = (164, 75) if ice else (161, 73)
    grid = np.arange((nx+1)*(ny+1)).reshape(ny+1, nx+1)
    y, x = np.indices(grid.shape, dtype='f')
    # Sub-cell jitter and the less distorted diagonal prevent regular fans.
    for t, size in ((x, nx), (y, ny)):
        t[1:-1, 1:-1] += rng.uniform(-.19, .19, (ny-1, nx-1))
        t /= size
    height = map_coordinates(z, [y*(z.shape[0]-1), x*(z.shape[1]-1)], order=1)
    height = bottom+(height-bottom)*((peak-bottom)/(height.max()-bottom))
    xyz = np.stack(((x-.5)*width, (y-.5)*depth, height), axis=-1)
    a, b, c, d = grid[:-1,:-1], grid[:-1,1:], grid[1:,:-1], grid[1:,1:]
    split = abs(height[:-1,:-1]-height[1:,1:]) < abs(height[1:,:-1]-height[:-1,1:])
    faces = np.where(split[...,None], np.stack((a,b,d,a,d,c),-1),
                     np.stack((a,b,c,b,d,c),-1)).reshape(-1,3)
    uv = np.stack((x, y), axis=-1).reshape(-1, 2)*.999+.0005
    pos = gltf(xyz.reshape(-1, 3))
    na, nb, nc = pos[faces].transpose(1,0,2)
    fn = unit(np.cross(nb-na, nc-na))
    assert np.all(fn[:,1] > 0)
    normal = np.zeros_like(pos)
    for ids in faces.T:
        np.add.at(normal, ids, fn)
    normal = unit(normal)
    ring = np.concatenate([grid[0,:-1], grid[:-1,-1], grid[-1,:0:-1], grid[:0:-1,0]])
    start = len(pos)
    ids = np.arange(start, start+len(ring))
    pos = np.vstack((pos, pos[ring], [0,bottom,0]))
    uv = np.vstack((uv, uv[ring], [.5,.5]))
    normal = np.vstack((normal, np.tile([0,-1,0], (len(ring)+1,1))))
    faces = np.vstack((faces, np.stack((np.roll(ids,-1),ids,np.full_like(ids,len(pos)-1)),axis=1)))
    return pos, normal, uv, faces, [texture]


def escarpment(rng):
    """Strata bank up towards the left, drop across two faults and shed
    overlapping slabs onto the road-facing talus apron (local -Y, glTF +Z).
    """
    shapes = []
    for k,(z, thick, extent, setback) in enumerate((
        (-1.1,3.85,11.55,0.), (.38,1.7,11.8,-.18), (1.16,.73,11.35,.08),
        (1.78,1.04,10.95,.28), (2.38,.47,10.65,.49), (2.95,1.02,9.91,.62),
        (3.55,.61,8.42,.96), (4.08,.82,7.6,1.2), (4.52,.35,4.75,1.37)
    )):
        count = [4,5,5,4,5,4,4,3,2][k]
        joins = np.linspace(-extent/2, extent/2, count+1)
        joins[1:-1] += rng.uniform(-.35,.35,count-1)
        for a,b in zip(joins,joins[1:]):
            x = (a+b)/2 - k*.14
            y = setback + rng.uniform(-.25,.31)
            dip = -.072 + rng.uniform(-.038,.021)
            uplift = -.27 if x < -2.1 else -.43 if x>2.39 else 0.
            mass = [(b-a)*1.25, 4.99-.17*k+rng.uniform(-.28,.18), thick*1.3]
            shapes.append(block(rng, [x, y, z+dip*x+uplift], mass,
                                8, rng.uniform(-.25,.24), dip, True))
    for i in range(45):
        r = rng.uniform(.35,1.76) if i < 11 else rng.uniform(.14,.76)
        x = rng.uniform(-5.45,5.45)
        y = rng.uniform(-2.98,-1.75) - .19*np.sin(x)
        shapes.append(block(rng, [x,y,r*.11-.05], [r,r*.76,r*rng.uniform(.35,.92)],
                            7 if i<11 else 5, rng.uniform(-2.,2.), rng.uniform(-.51,.43)))
    tri = np.concatenate(shapes)
    pts = tri.reshape(-1,3)
    pts[:,:2] -= (pts[:,:2].max(axis=0)+pts[:,:2].min(axis=0))*.5
    pts[:,:2] *= [12.,6.]/np.ptp(pts[:,:2],axis=0)
    pts[:,2] *= np.where(pts[:,2]>0, 4.8/pts[:,2].max(), -3./pts[:,2].min())
    normal = unit(np.cross(tri[:,1]-tri[:,0], tri[:,2]-tri[:,0]))
    axes = np.array([[1,2], [0,2], [0,1]])[abs(normal).argmax(axis=1)]
    uv = np.take_along_axis(tri, axes[:,None,:], axis=2)/[3.86,-3.86]
    start = 0
    for shape in shapes:
        uv[start:start+len(shape)] += rng.uniform(0., 1., 2)
        start += len(shape)
    indices = np.arange(len(pts)).reshape(-1,3)
    return (gltf(pts), gltf(np.repeat(normal, 3, axis=0)), uv.reshape(-1,2), indices,
            list(slate(rng, 1024)))


def write(code, mesh, *, version='V01'):
    pos, normal, uv, faces, textures = mesh
    # Duplicate UV/normal seams remain topologically closed in position space.
    unique, vertices = np.unique(pos, axis=0, return_inverse=True)
    indices = vertices.reshape(-1)[faces]
    edges = np.stack((indices, np.roll(indices,-1,1)),axis=-1).reshape(-1,2)
    sides, count = np.unique(np.sort(edges,axis=1), axis=0, return_counts=True)
    assert (count==2).all() and not np.any(sides[:,0]==sides[:,1])
    assert np.allclose(np.linalg.norm(normal,axis=1),1)
    tangent = tangent_frame(pos, uv, normal, faces, [])
    attrs = {}
    pbr = dict(baseColorTexture=dict(index=0), roughnessFactor=.92, metallicFactor=0.)
    material = dict(name='M_'+code, pbrMetallicRoughness=pbr)
    if len(textures)==3:
        material.update(normalTexture=dict(index=1), occlusionTexture=dict(index=2))
        pbr.update(metallicRoughnessTexture=dict(index=2), roughnessFactor=1.)
    name = 'SM_'+code
    doc = dict(asset=dict(version='2.0',generator='Ridge Ride Alps'), scene=0,
               scenes=[dict(nodes=[0])], nodes=[dict(name=name,mesh=0)],
               meshes=[dict(name=name, primitives=[dict(attributes=attrs, indices=4, material=0)])],
               materials=[material], textures=[], images=[], bufferViews=[], accessors=[])
    data = bytearray()

    def store(payload, **fields):
        doc['bufferViews'].append(dict(buffer=0, byteOffset=len(data), byteLength=len(payload), **fields))
        data.extend(payload)
        data.extend(bytes(-len(data)%4))
        return len(doc['bufferViews'])-1

    for key, source in zip(('POSITION','NORMAL','TANGENT','TEXCOORD_0',None),
                           (pos,normal,tangent,uv,faces.ravel())):
        array = source.astype('<f4' if key else '<u2')
        assert np.isfinite(array).all() and len(pos) < 65536
        if key:
            attrs[key] = len(doc['accessors'])
        doc['accessors'].append(dict(bufferView=store(array.tobytes(),target=34962 if key else 34963),
                                     count=len(array), componentType=5126 if key else 5123,
                                     min=np.atleast_1d(array.min(0)).tolist(), max=np.atleast_1d(array.max(0)).tolist(),
                                     type=f'VEC{array.shape[1]}' if key else 'SCALAR'))
    for i, (key, png) in enumerate(zip(('BaseColor','Normal','ORM'),textures)):
        label = f'T_{code}_{key}'
        doc['images'].append(dict(name=label, bufferView=store(png), mimeType='image/png'))
        doc['textures'].append(dict(name=label,source=i))
    doc['buffers'] = [dict(byteLength=len(data))]
    meta = json.dumps(doc,separators=(',',':')).encode()
    meta += b' '*(-len(meta)%4)
    dest = WORK/code/version/'Export'/(name+'.glb')
    dest.parent.mkdir(exist_ok=True, parents=True)
    with dest.open('wb') as f:
        f.write(struct.pack('<4sIII4s',b'glTF',2,28+len(data)+len(meta),len(meta),b'JSON'))
        f.write(meta)
        f.write(struct.pack('<I4s',len(data),b'BIN'))
        f.write(data)
    print(name,len(faces),'triangles',len(unique),'unique points, bounds',
          pos.min(axis=0),pos.max(axis=0),flush=True)


if __name__ == '__main__':
    write('J07', massif(np.random.default_rng(12801), True, 2800,1350,1250,-850))
    write('J08', massif(np.random.default_rng(14673), False, 3300,1600,1000,-900))
    write('J09', escarpment(np.random.default_rng(17294)))
