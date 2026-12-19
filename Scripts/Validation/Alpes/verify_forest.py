"""Check both authored mesh levels and the shared foliage texture of each pair."""
from pathlib import Path
import json
import struct
from io import BytesIO

import numpy as np
from PIL import Image


def check(ok, path):
    if not ok:
        raise ValueError(path)


def read(file, opaque=False):
    data = file.read_bytes()
    magic,version,total,n = struct.unpack_from('<4sIII',data)
    check(magic==b'glTF' and version==2 and total==len(data),file)
    doc = json.loads(data[20:20+n])

    def view(i):
        v = doc['bufferViews'][i]
        first = 28+n+v.get('byteOffset',0)
        return data[first:first+v['byteLength']]

    def values(i,dim):
        a = doc['accessors'][i]
        dtype = {5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']]
        return np.frombuffer(view(a['bufferView']), dtype, count=a['count']*dim,
                             offset=a.get('byteOffset',0)).reshape(-1,dim)

    mesh, = doc['meshes']
    part, = mesh['primitives']
    mat, = doc['materials']
    if opaque:
        check(mat.get('alphaMode','OPAQUE')=='OPAQUE',file)
    else:
        check(mat['alphaMode']=='MASK' and mat['doubleSided'],file)
    pts,uv,normals = [values(part['attributes'][key],size) for key,size in
                      [('POSITION',3),('TEXCOORD_0',2),('NORMAL',3)]]
    check(len(pts)==len(uv)==len(normals) and np.isfinite(pts).all(),file)
    check(uv.min()>=0 and uv.max()<=1 and np.allclose(np.linalg.norm(normals,axis=1),1.,atol=.001),file)
    triangles = values(part['indices'],1).reshape(-1,3)
    check(triangles.max()<len(pts),file)
    a,b,c = pts[triangles].transpose(1,0,2)
    check(np.linalg.norm(np.cross(b-a,c-a),axis=1).min()>1e-8,file)
    png = view(doc['images'][0]['bufferView'])
    with Image.open(BytesIO(png)) as atlas:
        if opaque:
            check(atlas.size in ((1024,1024),(2048,2048)) and atlas.mode=='RGB',file)
        else:
            check(atlas.size==(2048,2048) and atlas.mode=='RGBA' and atlas.getextrema()[3]==(0,255),file)
    return png, len(triangles), pts.min(0), pts.max(0)


def verify_meshes():
    root = Path(__file__).resolve().parents[3]
    for key in ('H03','K01','K02','K03','J01','J02','J03'):
        near,far = sorted((root/'Assets/Environment/Work'/key/'V02/Export').glob('*.glb'))
        img,n,low,high = read(near)
        other,m,low2,high2 = read(far)
        check(img==other and m<=400 and m<n<=5200,key)
        check(low[1]<0 and low2[1]<0 and high[1]>0 and high2[1]>0,key)
        check(abs(high[1]-high2[1])<max(.1,high[1]*.10),key)
        print(f'{key} LOD0 {n}, LOD1 {m}, height above ground {high[1]:.2f} m, matching RGBA atlas')


if __name__=='__main__':
    verify_meshes()
