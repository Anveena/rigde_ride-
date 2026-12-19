"""Author two Alpine understorey clusters. Run at project root with Pillow, numpy, scipy."""
from io import BytesIO
import json
from math import pi, sin, cos, sqrt
from pathlib import Path
from random import Random
import struct

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

from mesh import Part, gltf, unit


def tint(rgb, mult):
    return tuple(max(0, min(255, round(c * mult))) for c in rgb)


def leaf(draw, start, end, width, rgb, bend=0):
    """Tapered sides with a dark fold and lit main vein."""
    a = np.asarray(start)
    stem = np.array(end) - a
    side = unit(np.array([-stem[1], stem[0]]))
    path = [a + t * stem + bend * sin(pi*t) * side for t in np.linspace(0, 1, 11)]
    spine = [tuple(p) for p in path]
    for s in [-1, 1]:
        edge = [tuple(p + s * width * (sin(pi*j/10)**.77) * side) for j,p in enumerate(path)]
        draw.polygon(spine + edge[::-1], tint(rgb, .83 if s < 0 else 1.08))
    draw.line(spine, tint(rgb, 1.21), max(1, round(width*.14)))


def meadow_tile(draw, tile, r):
    # Coordinates use a 1024 px upright card with its bottom 12% in the ground.
    u = r.uniform
    palette = [(80,117,65), (108,138,74), (111,139,77), (71,101,57)]
    if tile == 3:
        # Umbels, each with an uneven branching stem and a cluster of tiny white flowers.
        for x,y in [(298,380), (697,277), (448,148)]:
            mid = (x + u(-75,75), 612)
            base = (u(393,620), 1037)
            draw.line([base,mid,(x,y)], (96,123,60), 10)
            draw.line([base,mid,(x,y)], (145,166,88), 4)
            for i in range(7):
                t = (i+1)/9
                p = np.array(mid)*(1-t) + np.array([x,y])*t
                leaf(draw,p, p+[(-1)**i*u(58,144),u(-135,-53)], u(9,24),
                     tint((86,128,54), u(.8,1.1)), 16)
            for i in range(10):
                dx = u(-149,149)
                cy = y-87 + abs(dx)*.35 + u(-17,17)
                cx = x+dx
                draw.line([(x,y+30),(cx,cy)],(156,168,91),5)
                for j in range(5):
                    a,b = cx+u(-22,22),cy+u(-12,12)
                    c = u(.76,1.05)
                    for k in range(5):
                        p,q = a+9*cos(1.257*k), b+8*sin(1.257*k)
                        draw.ellipse((p-7,q-6,p+7,q+6), tint((244,245,231),c))
                    draw.ellipse((a-4,b-4,a+4,b+4), (232,196,86))
    for j in range(9 if tile == 3 else 38):
        x = u(222,800)
        z = u(524 if tile == 3 else 46,770)
        dx = (x-512) * u(.18,1.09) + u(-163,163)
        tip = min(990,max(34, x+dx))
        col = tint(palette[tile], u(.65,1.32))
        if r.random()<.12:
            col = tint((160,150,86), u(.65,1.11))
        if tile == 2 and j%4 == 0:
            top = max(z,215)
            draw.line([(x,1034), (tip,top)],col,7)
            for i in range(17):
                p = (tip,top+8*i)
                leaf(draw,p,(tip+(-1)**i*u(8,22),p[1]-u(36,85)),u(3,7),
                     tint((192,178,110),u(.75,1.18)))
        else:
            leaf(draw,(x,1050),(tip,z),u(8,23),col,dx*.22)


def fern_tile(draw, tile, r):
    u = r.uniform
    color = [(71,123,51),(94,144,60),(104,151,56),(64,109,48)][tile]
    off = u(-48,48)
    def stalk(t):
        return np.array([512+off*sin(pi*t), 1044-992*t])
    draw.line([tuple(stalk(t)) for t in np.linspace(0,1,40)],tint(color,1.24),15)
    count = 8 if tile == 3 else 23
    for i in range(count):
        for direction in [-1,1]:
            t = .19+.76*(i+u(-.12,.14))/count+direction*.007
            p = stalk(t)
            width = (1-(t-.23)**1.22 if t>.23 else 1.)
            span = u(327,404)*width
            h = min(u(65,132),p[1]-34)
            tip = p+[span*direction, -h]
            c = tint(color, u(.81,1.15)*(.82+.35*t))
            if tile == 3:
                leaf(draw,p,tip,48*width+16,c,21*direction)
            else:
                # Alternating pinnae and fine serrations along their midribs.
                leaf(draw,p,tip,15*width+3,c,5*direction)
                for j in range(12):
                    f = .12+.067*j
                    root = p*(1-f)+tip*f
                    for side in [-1,1]:
                        blade = root+[direction*span*.093,side*(12+16*width)*(1-.47*f)-h*.07]
                        leaf(draw,root,blade,(4+7*width)*(1-.32*f),tint(c,u(.84,1.12)))
    leaf(draw,stalk(.90),stalk(1)+[4,-31],22,color)


def atlas(fern):
    r = Random(7003+fern)
    result = Image.new('RGBA',(1024,1024))
    for i in range(4):
        tile = Image.new('RGBA',(1024,1024))
        (fern_tile if fern else meadow_tile)(ImageDraw.Draw(tile),i,r)
        cut = np.asarray(tile.resize((512,512),Image.Resampling.LANCZOS)).copy()
        cut[:5,:,3] = cut[-5:,:,3] = cut[:,:5,3] = cut[:,-5:,3] = 0
        # Dark contact tones and colour dilation at alpha boundaries for distant mips.
        shade = np.interp(np.arange(512),[0,160,370,509],[1.13,1.,.72,.37])
        rgb = cut[:,:,:3] * shade[:,None,None]
        near = distance_transform_edt(cut[:,:,3]<64,return_distances=False,return_indices=True)
        cut[:,:,:3] = rgb[tuple(near)].clip(0,255).astype('u1')
        result.paste(Image.fromarray(cut), (i%2*512, i//2*512))
    buf = BytesIO()
    result.save(buf,format='PNG')
    return buf.getvalue()


def cluster(key, material, fern):
    part = Part(key,material,mask=True,both=True)
    r = Random(12470+fern)
    u = r.uniform
    # Work in centimetres, in a right-handed Z-up frame. Each strip curves and
    # twists independently so the plant keeps volume when viewed from above.
    clumps = [(0,0,1.)]
    if fern:
        clumps += [(-28,9,.79),(26,-8,.72)]
    else:
        for i in range(8):
            a = pi*i/4+u(-.2,.2)
            clumps.append((cos(a)*u(30,41),sin(a)*u(20,31),u(.69,1.02)))
    for n,(x,y,s) in enumerate(clumps):
        for j in range(18 if fern else 6):
            a = j*2.39996 + n*1.13 + u(-.23,.23)
            radial = np.array([cos(a),sin(a),0])
            side = np.array([-sin(a),cos(a),0])
            if fern:
                inner = j/17
                tile = r.randrange(3) if j%4 else 3
                rise = (22+40*inner)*s*u(.79,1.08)
                reach = (57-40*inner)*s*u(.88,1.1)
                bow = (18-13*inner)*s
                width = u(14,24)*s
                steps = 5
            else:
                tile = 3 if j==0 and n%2==0 else r.choice([0,0,1,1,2])
                rise = u(46,54)*s if tile==3 else u(25,45)*s
                reach = u(3,8) if tile==3 else u(8,21)
                bow = u(2,6)
                width = u(23,34)*s
                steps = 3
            twist = u(-.66,.66)
            foot = np.array([x,y,-5.5]) + radial*u(.4,3)
            rows = []
            for k in range(steps+1):
                t = k/steps
                pos = foot + radial*(reach*t**1.46)
                pos[2] += (rise+5.5)*t + bow*sin(pi*t)
                edge = (side*cos(t*twist)+np.array([0,0,1])*sin(t*twist))*(width*.5)
                rows.append([(pos + sign*edge, ((tile%2 + (.012 if sign<0 else .988))*.5,
                                                 (tile//2+.988-.976*t)*.5)) for sign in [-1,1]])
            part.grid(rows,flip=True)
    return part


def save(key,material,fern):
    part = cluster(key,material,fern)
    positions = gltf([v[0] for v in part.verts])/100
    uv = np.array([v[1] for v in part.verts])
    indices = np.array(part.tris)
    assert len(indices) <= (550 if fern else 400)
    a,b,c = positions[indices].transpose(1,0,2)
    cross = np.cross(b-a,c-a)
    assert np.linalg.norm(cross,axis=1).min()>1e-7
    normals = np.zeros_like(positions)
    for col in indices.T:
        np.add.at(normals,col,cross)
    normals = unit(unit(normals)+[0,.45,0])
    views,accessors,data = [],[],bytearray()

    def view(blob):
        views.append(dict(buffer=0,byteOffset=len(data),byteLength=len(blob)))
        data.extend(blob)
        data.extend(bytes(-len(data)%4))
        return len(views)-1

    def accessor(values,index=False):
        v = np.asarray(values,dtype='<u2' if index else '<f4')
        assert np.isfinite(v).all()
        slot = view(v.tobytes())
        views[slot]['target'] = 34963 if index else 34962
        accessors.append(dict(bufferView=slot,count=len(v),componentType=5123 if index else 5126,
                              type='SCALAR' if index else f'VEC{v.shape[1]}',
                              min=np.atleast_1d(v.min(0)).tolist(),max=np.atleast_1d(v.max(0)).tolist()))
        return len(accessors)-1

    name = 'SM_'+key
    attrs = dict(POSITION=accessor(positions),NORMAL=accessor(normals),TEXCOORD_0=accessor(uv))
    primitive = dict(attributes=attrs,indices=accessor(indices.ravel(),True),material=0)
    image = dict(name=material+'_BaseColor',bufferView=view(atlas(fern)),mimeType='image/png')
    mat = dict(name=material,doubleSided=True,alphaMode='MASK',alphaCutoff=.33,
               pbrMetallicRoughness=dict(metallicFactor=0,roughnessFactor=.85,baseColorTexture=dict(index=0)))
    glb = dict(asset=dict(version='2.0',generator='Ridge Ride Alpine Flora'),
               scene=0,scenes=[dict(nodes=[0])],nodes=[dict(name=name,mesh=0)],
               meshes=[dict(name=name,primitives=[primitive])],materials=[mat],
               images=[image],textures=[dict(source=0)],accessors=accessors,bufferViews=views,
               buffers=[dict(byteLength=len(data))])
    doc = json.dumps(glb,separators=(',',':')).encode()
    doc += b' '*(-len(doc)%4)
    out = Path('Assets/Environment/Work')/key/'V01'/'Export'
    out.mkdir(parents=True,exist_ok=True)
    with (out/(name+'.glb')).open('wb') as f:
        f.write(struct.pack('<4sIII4s',b'glTF',2,28+len(doc)+len(data),len(doc),b'JSON'))
        f.write(doc)
        f.write(struct.pack('<I4s',len(data),b'BIN'))
        f.write(data)
    print(name,len(indices),positions.min(0),positions.max(0))


if __name__ == '__main__':
    save('G03','Meadow',False)
    save('G04','Fern',True)
