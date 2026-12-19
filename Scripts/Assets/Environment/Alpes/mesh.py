"""Small mesh builder for Alpes. Author in RH Z-up cm, glTF in RH Y-up m."""
import csv
import json
import struct
from pathlib import Path
import numpy as np

WORK = Path('Assets/Environment/Work')
with open('Assets/Maps/Alpes/Placement/Placement.csv', encoding='utf-8-sig') as f:
    ROW = {int(r['feature_id']): r for r in csv.DictReader(f)}


def site(index):
    r = ROW[index]
    return np.array([[float(r[f'{e}_{k}_cm']) for k in ('X', 'Y', 'groundZ')] for e in 'AB'])


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-10)


def gltf(p):
    return np.asarray(p)[..., [0, 2, 1]]*[1, 1, -1]


def tangent_frame(pos, uv, normal, indices, seams):
    # Accumulate the derivatives in glTF UV space. Split caps and mirrored
    # islands already have independent vertices in the generated mesh.
    a, b, c = indices.T
    edge1, edge2 = pos[b]-pos[a], pos[c]-pos[a]
    du1, dv1 = (uv[b]-uv[a]).T
    du2, dv2 = (uv[c]-uv[a]).T
    det = du1*dv2-du2*dv1
    assert np.all(abs(det)>1e-12)
    ds = unit((edge1*dv2[:,None]-edge2*dv1[:,None])/det[:,None])
    dt = unit((edge2*du1[:,None]-edge1*du2[:,None])/det[:,None])
    frame = np.zeros((len(pos),6))
    for col in indices.T:
        np.add.at(frame,col,np.column_stack((ds,dt)))
    for i,j in seams:
        frame[i] = frame[j] = frame[i]+frame[j]
    t = frame[:,:3]
    t = unit(t-normal*(normal*t).sum(1,keepdims=True))
    sign = np.where((np.cross(normal,t)*frame[:,3:]).sum(1)<0,-1,1)
    assert np.allclose(np.linalg.norm(t,axis=1),1)
    return np.column_stack((t,sign))


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


class Part:
    def __init__(self, key, material, mask=False, both=False):
        self.directory = WORK/key/'V01'/'Textures'
        self.name, self.mask, self.both = material, mask, both
        self.verts, self.tris, self.seams = [], [], []

    def grid(self, rows, close=False, flip=False):
        # Each vertex consists of position, UV and optional linear RGB tint.
        for j, row in enumerate(rows):
            start = len(self.verts)
            self.verts.extend(row)
            if close:
                self.seams.append((start, start+len(row)-1))
            if j:
                for i in range(start, start+len(row)-1):
                    a = i-len(row)
                    for face in ((a, a+1, i), (i, a+1, i+1)):
                        self.tris.append(face[::-1] if flip else face)

    def cap(self, ring, center, flip=False, scale=.43, uv=(.5, .5)):
        base = len(self.verts)
        self.verts.append((center, uv))
        for i, point in enumerate(ring):
            a = i*2*np.pi/len(ring)
            self.verts.append((point, (uv[0]+scale*np.cos(a), uv[1]+scale*np.sin(a))))
            face = (base, base+i+1, base+(i+1) % len(ring)+1)
            self.tris.append(face[::-1] if flip else face)

    def tube(self, path, radii, sides, cap=None, span=1, uv=(0, 1), tint=None):
        path = np.array(path, float)
        axes = unit(np.gradient(path, axis=0))
        side = np.eye(3)[np.argmin(abs(axes[0]))]
        rows = []
        for j, (p, axis, radius) in enumerate(zip(path, axes, radii)):
            side = unit(side-axis*axis.dot(side))
            up = np.cross(axis, side)
            t = j/(len(path)-1)
            row = []
            for i in range(sides+1):
                a = i*2*np.pi/sides
                v = p+radius*(np.cos(a)*side+np.sin(a)*up)
                tex = (t*span, i/sides) if cap is not None else (i/sides, uv[0]+(uv[1]-uv[0])*t)
                row.append((v, tex, tint if tint is not None else (1, 1, 1)))
            rows.append(row)
        self.grid(rows, True)
        for j in (0, -1):
            (cap or self).cap([r[0] for r in rows[j][:-1]], path[j], j == 0,
                              .42 if cap else .004, (.5, .5 if cap else uv[j]))


def export(key, variant, lod, parts, anchors, **notes):
    root = WORK/key/'V01'
    out = root/'Export'
    out.mkdir(exist_ok=True, parents=True)
    basename = f'SM_{key}_{variant}_LOD{lod}'
    nodes = [dict(name=basename, mesh=0, children=list(range(1, len(anchors)+1)))]
    for name, pos in anchors.items():
        nodes.append(dict(name=name, translation=(gltf(pos)/100).tolist()))
    if lod == 0:
        path = root/'anchors.json'
        meta = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
        meta[variant] = dict(parent=f'SM_{key}_{variant}_LOD<n>', axes='UE cm +X forward +Y right +Z up, GLB (X,Z,Y)/100',
                             rotationXYZ=[0, 0, 0], scale=[1]*3,
                             translation={k:(np.array(v)*[1,-1,1]).tolist() for k,v in anchors.items()}, **notes)
        write_json(path, meta)

    data = bytearray()
    primitives = []
    doc = dict(asset=dict(version='2.0', generator='Ridge Ride Alpes'), scene=0,
               scenes=[dict(nodes=[0])], nodes=nodes, meshes=[dict(name=basename, primitives=primitives)],
               materials=[], textures=[], images=[], bufferViews=[], accessors=[])

    def view(blob):
        doc['bufferViews'].append(dict(buffer=0, byteLength=len(blob), byteOffset=len(data)))
        data.extend(blob)
        data.extend(bytes(-len(data) % 4))
        return len(doc['bufferViews'])-1

    def accessor(a, index=False):
        arr = np.array(a, '<u2' if index else '<f4')
        assert np.isfinite(arr).all()
        buffer = view(arr.tobytes())
        doc['bufferViews'][buffer]['target'] = 34963 if index else 34962
        doc['accessors'].append(dict(bufferView=buffer, count=len(arr),
                                     min=np.atleast_1d(arr.min(0)).tolist(), max=np.atleast_1d(arr.max(0)).tolist(),
                                     componentType=5123 if index else 5126, type='SCALAR' if index else f'VEC{arr.shape[1]}'))
        return len(doc['accessors'])-1

    for i, part in enumerate(parts):
        def texture(channel):
            p = part.directory/f'{part.name}_{channel}.png'
            idx = len(doc['images'])
            doc['images'].append(dict(name=p.stem, bufferView=view(p.read_bytes()), mimeType='image/png'))
            doc['textures'].append(dict(source=idx))
            return dict(index=idx)

        pbr = dict(baseColorTexture=texture('BaseColor'))
        mat = dict(name=part.name, doubleSided=part.both, pbrMetallicRoughness=pbr)
        if part.mask:
            mat.update(alphaMode='MASK', alphaCutoff=.38)
            pbr.update(metallicFactor=0, roughnessFactor=.84)
        else:
            mat.update(normalTexture=texture('Normal'), occlusionTexture=texture('ORM'))
            pbr['metallicRoughnessTexture'] = mat['occlusionTexture']
        doc['materials'].append(mat)
        pos = gltf([v[0] for v in part.verts])/100
        idx = np.array(part.tris)
        assert len(pos) < 65535
        a,b,c = pos[idx].transpose(1,0,2)
        normal = np.zeros_like(pos)
        cross = np.cross(b-a, c-a)
        assert np.linalg.norm(cross, axis=1).min() > 1e-12, basename
        for col in idx.T:
            np.add.at(normal, col, cross)
        for a, b in part.seams:
            normal[a] = normal[b] = normal[a]+normal[b]
        uv = np.array([v[1] for v in part.verts])
        normal = unit(normal)
        attrs = dict(POSITION=accessor(pos), NORMAL=accessor(normal), TEXCOORD_0=accessor(uv))
        if not part.mask:
            attrs['TANGENT'] = accessor(tangent_frame(pos,uv,normal,idx,part.seams))
        if any(len(v)>2 for v in part.verts):
            attrs['COLOR_0'] = accessor([v[2] if len(v)>2 else [1]*3 for v in part.verts])
        primitives.append(dict(attributes=attrs, indices=accessor(idx.ravel(), True), material=i))
    doc['buffers'] = [dict(byteLength=len(data))]
    body = json.dumps(doc, separators=(',', ':')).encode()
    body += b' '*(-len(body) % 4)
    with (out/(basename+'.glb')).open('wb') as f:
        f.write(struct.pack('<4sIII4s', b'glTF', 2, 28+len(body)+len(data), len(body), b'JSON'))
        f.write(body)
        f.write(struct.pack('<I4s', len(data), b'BIN'))
        f.write(data)
    print(basename, sum(len(p.tris) for p in parts))
