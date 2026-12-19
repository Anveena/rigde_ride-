"""Generate the H06 Alpine crowd barrier. X long axis, +Y up, units in metres."""
from io import BytesIO
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image
from scipy.ndimage import zoom
from mesh import unit, tangent_frame

ROOT = Path('Assets/Environment/Work')


def atlas():
    rng = np.random.default_rng(6118)
    y,x = np.indices((512,512),dtype='f')/512
    scratches = zoom(rng.standard_normal((112,14)),(512/112,512/14),order=1)
    noise = rng.standard_normal(x.shape)*8
    mottling = zoom(rng.standard_normal((91,91)),(512/91,512/91),order=1)
    metal = [174,174,169] + (noise + scratches*4 + mottling*9 + 10*np.sin(y*18.4))[...,None]
    pattern = np.where(((x+.364*y)*4.25%1>.44)[...,None],[202,39,54],[240,231,213])
    cloth = pattern + (noise*.61 + 7*np.cos(151*x)+13*np.sin(39*x+y*5))[...,None]
    rgb = np.where((y<.5)[...,None],metal,cloth)
    out = BytesIO()
    Image.fromarray(rgb.clip(0,255).astype('uint8')).save(out,format='PNG')
    return out.getvalue()


class Barrier:
    def __init__(self):
        self.pos, self.norm, self.tex, self.tris = [], [], [], []

    def tube(self, path, radius, sides=8, caps=False, fabric=False):
        path = np.asarray(path, float)
        edges = unit(np.diff(path,axis=0))
        tangents = np.vstack([edges[0],unit(edges[:-1]+edges[1:]),edges[-1]])
        axis = np.array([0.,0.,1.]) if np.all(path[:,2]==path[0,2]) else np.array([1.,0.,0.])
        phi = np.linspace(0,2*np.pi,sides+1)
        length = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(path,axis=0),axis=1))]
        uv_y = .54 if fabric else .04
        for i,(point, tangent) in enumerate(zip(path,tangents)):
            around = np.cross(tangent,axis)
            normals = np.cos(phi[:,None])*axis + np.sin(phi[:,None])*around
            start = len(self.pos)
            self.pos.extend(point + normals*radius)
            self.norm.extend(normals)
            self.tex.extend((.03+.94*length[i]/length[-1],uv_y+.42*j/sides) for j in range(sides+1))
            if i:
                for b in range(start,start+sides):
                    a=previous+b-start
                    self.tris.extend([(a,a+1,b),(b,a+1,b+1)])
            previous=start
            if caps and (i==0 or i==len(path)-1):
                k=len(self.pos)
                self.pos.extend(point + normals[:-1]*radius)
                self.norm.extend([tangent if i else -tangent]*sides)
                self.tex.extend((.5+.18*np.cos(t),uv_y+.21+.18*np.sin(t)) for t in phi[:-1])
                for j in range(1,sides-1):
                    tri=(k,k+j,k+j+1)
                    self.tris.append(tri if i else tri[::-1])

    def frame(self):
        corner = np.linspace(0,np.pi/2,5)
        arc = np.stack([.95+.081*np.cos(corner),.950+.081*np.sin(corner),np.zeros(5)],axis=1)
        self.tube([(-1.031,-.05,0),*(arc*[ -1,1,1]),*arc[::-1],(1.031,-.05,0)],.019,10,True)
        self.tube([(-1.031,.177,0),(1.031,.177,0)],.015)
        for x in np.linspace(-.904,.904,15):
            self.tube([(x,.177,0),(x,1.031,0)],.008,6)
        for s in [-1,1]:
            x=s*.792
            self.tube([(x,-.024,-.326),(x,.282,-.038),(x,.282,.038),(x,-.024,.326)],.017,8,True)
            self.tube([(x,.297,0),(x,.158,0)],.015)
            self.tube([(x-s*.207,.177,0),(x,.283,0)],.012,6)
            for d in [-1,1]:
                self.tube([(x-.083,-.023,d*.31),(x+.083,-.023,d*.31)],.022,8,True)
            # Short reflective wraps leave the space between vertical bars visible.
            a,b = (.342,.70) if s>0 else (-.843,-.606)
            self.tube([(a,1.031,0),(b,1.031,0)],.022,10,True,True)
        for x in [.904,-.904]:
            self.tube([(x,.685,0),(x,.913,0)],.011,8,True,True)


def build():
    code = 'H06'
    frame = Barrier()
    frame.frame()
    pos,norm,uv,idx = map(np.array,(frame.pos,frame.norm,frame.tex,frame.tris))
    tangents = tangent_frame(pos,uv,norm,idx,[])
    assert np.allclose(np.linalg.norm(norm,axis=1),1)
    assert len(idx) <= 900, len(idx)
    print(code, len(idx), 'triangles', pos.min(0), pos.max(0))
    data = bytearray()
    views, access = [], []

    def pack(buf, **kw):
        views.append(dict(buffer=0,byteOffset=len(data),byteLength=len(buf),**kw))
        data.extend(buf)
        data.extend(bytes(-len(data)%4))
        return len(views)-1

    for i, a in enumerate((pos, norm, tangents, uv, idx.ravel())):
        arr = a.astype('<u2' if i==4 else '<f4')
        assert np.isfinite(arr).all()
        access.append(dict(bufferView=pack(arr.tobytes(),target=34963 if i==4 else 34962),
                           count=len(arr),componentType=5123 if i==4 else 5126,
                           min=np.atleast_1d(arr.min(0)).tolist(),max=np.atleast_1d(arr.max(0)).tolist(),
                           type='SCALAR' if i==4 else f'VEC{arr.shape[1]}'))
    image = dict(name='T_'+code+'_BaseColor',bufferView=pack(atlas()),mimeType='image/png')
    pbr = dict(baseColorTexture=dict(index=0),roughnessFactor=.59,metallicFactor=.22)
    prim = dict(attributes=dict(POSITION=0,NORMAL=1,TANGENT=2,TEXCOORD_0=3),indices=4,material=0)
    name = 'SM_'+code
    doc = dict(asset=dict(version='2.0', generator='Ridge Ride Village'),scene=0,
               scenes=[dict(nodes=[0])],nodes=[dict(name=name,mesh=0)],
               meshes=[dict(name=name,primitives=[prim])],materials=[dict(name='M_'+code,pbrMetallicRoughness=pbr)],
               textures=[dict(source=0)],images=[image],accessors=access,bufferViews=views,
               buffers=[dict(byteLength=len(data))])
    body=json.dumps(doc,separators=(',',':')).encode()
    body+=b' '*(-len(body)%4)
    out=ROOT/code/'V01'/'Export'
    out.mkdir(exist_ok=True, parents=True)
    (out/(name+'.glb')).write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(body)+len(data),len(body),b'JSON')+
                                   body+struct.pack('<I4s',len(data),b'BIN')+data)


if __name__=='__main__':
    build()
