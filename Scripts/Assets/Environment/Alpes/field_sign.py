"""Generate a double-faced alpine marker. +Y up, +Z front, arrow points +X."""
from pathlib import Path
from io import BytesIO
import json
import struct

import numpy as np
from PIL import Image, ImageDraw


def paint():
    im = Image.new("RGB", (1024, 512), (201, 33, 72))
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 460, 1023, 511), (57, 54, 54))
    draw.rectangle((512, 460, 1023, 511), (155, 155, 146))
    draw.polygon([(103, 178), (605, 178), (566, 69), (928, 225),
                  (566, 382), (605, 273), (103, 273)], (245, 239, 226))
    for x in [48, 975]:
        for y in [42, 410]:
            draw.ellipse((x-8, y-7, x+8, y+9), (76, 60, 56))
            draw.ellipse((x-6, y-6, x+6, y+6), (183, 181, 170))
            draw.line((x-4, y-3, x+4, y+3), (71, 62, 61), width=2)
    rng = np.random.default_rng(364)
    for _ in range(680):
        x, y = int(rng.integers(0, 1024)), int(rng.integers(0, 450))
        if rng.random() < .8:
            y = int(rng.choice([7, 444])+rng.normal(0, 5))
        draw.line((x, y, x+rng.integers(1, 10), y-rng.integers(-1, 3)),
                  (182, 139, 123), width=int(rng.integers(1, 4)))
    arr = np.array(im, dtype=float)
    arr += rng.normal(0, 4.5, (512, 1024, 1))
    arr[:451] -= np.linspace(0, 14, 451)[:, None, None]
    buf = BytesIO()
    Image.fromarray(arr.clip(0,255).astype('uint8')).save(buf, format='PNG')
    return buf.getvalue()


def build():
    vertices, normals, coords, indices = [], [], [], []

    def face(points, uv):
        points = np.array(points)
        n = np.cross(points[1]-points[0], points[2]-points[0])
        n /= np.linalg.norm(n)
        first = len(vertices)
        vertices.extend(points)
        normals.extend([n]*len(points))
        coords.extend(uv)
        for i in range(2, len(points)):
            indices.extend([first, first+i-1, first+i])

    pole = [(.12,.925),(.35,.925),(.35,.98),(.12,.98)]
    edge = [(.64,.925),(.92,.925),(.92,.98),(.64,.98)]
    # Both faces point in the same physical direction. Viewing from -Z mirrors the arrow.
    ring = [(-.363,.935),(.363,.935),(.375,.947),(.375,1.253),(.363,1.265),
            (-.363,1.265),(-.375,1.253),(-.375,.947)]
    for side in [1, -1]:
        pts = ring[::side]
        face([(x,y,.015*side) for x,y in pts],
             [(.5+x*1.318, (1.265-y)*2.61+.008) for x,y in pts])
    for a, b in zip(ring, ring[1:]+ring[:1]):
        face([(*a,.015),(*a,-.015),(*b,-.015),(*b,.015)],edge)
    theta = np.arange(10)*np.pi/5
    def shaft(y):
        return [(.013*np.cos(t),y,.013*np.sin(t)) for t in theta]
    low, high = shaft(-.2), shaft(.96)
    for i in range(10):
        j=(i+1)%10
        face([low[i],high[i],high[j],low[j]],pole)
    uv=[(.25+.08*np.cos(t),.95+.02*np.sin(t)) for t in theta]
    face(low,uv)
    face(high[::-1],uv[::-1])

    blob = bytearray()
    views, access = [], []
    def pack(data, **kwargs):
        views.append(dict(buffer=0,byteOffset=len(blob),byteLength=len(data),**kwargs))
        blob.extend(data)
        blob.extend(bytes(-len(blob)%4))
        return len(views)-1

    for k,values in enumerate([vertices,normals,coords,indices]):
        arr=np.asarray(values,dtype='<u2' if k==3 else '<f4')
        access.append(dict(bufferView=pack(arr.tobytes(),target=34963 if k==3 else 34962),
                           count=len(arr),min=np.atleast_1d(arr.min(0)).tolist(),
                           max=np.atleast_1d(arr.max(0)).tolist(),
                           type=['VEC3','VEC3','VEC2','SCALAR'][k],componentType=5123 if k==3 else 5126))
    picture=pack(paint())
    material=dict(name='Waymark',pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),
                                                          metallicFactor=0,roughnessFactor=.74))
    primitive=dict(attributes=dict(POSITION=0,NORMAL=1,TEXCOORD_0=2),indices=3,material=0)
    doc=dict(asset=dict(version='2.0'),scene=0,scenes=[dict(nodes=[0])],nodes=[dict(name='SM_G06',mesh=0)],
             meshes=[dict(name='SM_G06',primitives=[primitive])],materials=[material],
             textures=[dict(source=0)],images=[dict(name='Waymark_BaseColor',bufferView=picture,mimeType='image/png')],
             accessors=access,bufferViews=views,buffers=[dict(byteLength=len(blob))])
    data=json.dumps(doc,separators=(',',':')).encode()
    data+=b' '*(-len(data)%4)
    out=Path('Assets/Environment/Work/G06/V01/Export/SM_G06.glb')
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(data)+len(blob),len(data),b'JSON')+
                    data+struct.pack('<I4s',len(blob),b'BIN')+blob)
    print(out,len(indices)//3,access[0])


if __name__ == '__main__':
    build()
