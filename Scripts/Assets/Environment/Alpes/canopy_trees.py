"""Original isolated forest trees. Execute from Sports root with NumPy, Pillow and SciPy.
Authoring coordinates in cm, RH +Z. Tree base on (0,0,0). Geometry only, no collision.
"""
import json
import struct
from pathlib import Path
from io import BytesIO
from math import sin,cos,pi,sqrt
from random import Random

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, map_coordinates
from mesh import Part, unit, gltf
from field_flora import tint

UP = np.array([0.,0.,1.])
ZERO = np.zeros(3)
BARK = 768


def bark_image(beech):
    """Fractured, vertically fibrous spruce and softer, lichen-mottled beech."""
    h,w = 2048,BARK
    y,x = np.indices((h,w),dtype=np.float32)
    rng = np.random.default_rng(7613+beech)
    def fb(dx,dy):
        a = rng.normal(size=(round(h/dy),round(w/dx))).astype('f')
        return map_coordinates(a, [y*a.shape[0]/h,x*a.shape[1]/w], mode='grid-wrap',order=1)
    macro = fb(88,275)
    fleck = fb(22,32)
    haze = fb(7,14)
    moss = fb(32,67)*.8+fb(12,15)*.44+fb(4,5)*.21
    x += 11*fb(45,124)+4*fb(15,60)+1.6*fb(5,12)
    y += 6*fb(18,51)
    trunk = fb(27,162)
    plate = fb(13,46)
    noise = fb(3,9)
    spall = abs(plate+.27*noise+.33*trunk)
    if beech:
        grain = 6*fb(2,7) + 8*fb(35,8)+6*trunk + 3*noise+7*macro
        lent = np.clip(1.2*fb(11,2)+.35*haze-2.1,0,1)
        grain -= 48*lent
        grain += 17*np.roll(lent,2,0)
        base = [129,125,110]
    else:
        grain = 11*macro+13*trunk+12*plate+9*noise+5*fb(2,6)
        seam = np.clip(1.-spall*4,0,1)
        grain -= 32*seam
        grain += 13*np.roll(seam,2,axis=1)
        base = [109,91,75]
    # Broken ring scars after shed limbs.
    for _ in range(13 if beech else 20):
        cx,cy = rng.uniform(40,w-40),rng.uniform(20,h-20)
        radius = rng.uniform(8,29)
        d = np.sqrt(((x-cx)/radius)**2+((y-cy)/(radius*1.22))**2)
        grain += -42*np.exp(-d*d*4)-31*np.exp(-((d-.74)*7)**2)+26*np.exp(-((d-1.1)*5)**2)
    grain += rng.normal(0,5,size=(h,w))
    color = grain[:,:,None]+base
    lichens = np.clip((moss+.31*noise+.12*fleck-1.)*2.,0.,.92)
    color += lichens[:,:,None]*([19,33,12] if not beech else [27,36,20])
    stain = np.clip((y-1610)/325+.35*haze+.2*fleck,0,1)
    color *= (1-.39*stain[:,:,None])
    return Image.fromarray(color.clip(14,223).astype('u1'))


def beech_leaf(d, pos, end, color, width, r):
    v = end-pos
    w = np.array([-v[1],v[0]])*width/np.linalg.norm(v)
    for side in [-1,1]:
        p = [tuple(pos),tuple(end)]
        for i in range(9,0,-1):
            t = i*.1
            p.append(tuple(pos+t*v + side*w*(sin(pi*t)**.84)*(1.17-.42*t)))
        d.polygon(p,tint(color,1.12 if side==1 else .84))
        for i in range(5):
            t = .11+i*.144
            d.line([tuple(pos+t*v),tuple(pos+(t+.14)*v+w*side*.76*sin(pi*(t+.12)))],
                   tint(color,1.17),1)
    d.line([tuple(pos),tuple(end)],tint(color,1.31),1)


def foliage(beech, tile):
    """Four independent radial sprays, shaded from their attachment outward."""
    im = Image.new('RGBA',(640,1024))
    d = ImageDraw.Draw(im)
    r = Random(122+tile+4*beech)
    u = r.uniform
    palette = ([(73,127,52),(112,156,63),(63,107,54),(93,136,61)] if beech
               else [(46,88,54),(66,102,58),(37,68,51),(58,90,62)])
    tone = palette[tile]
    def stem(t):
        return np.array([320+24*sin(t*7+tile)*t,1008-904*t])
    for i in range(22):
        d.line([tuple(stem(i/22)),tuple(stem((i+1)/22))],(89,77,53),15-i//2)
    for i in range(18 if beech else 32):
        t = .045+.92*i/(18 if beech else 32)
        p = stem(t)
        s = 1 if i%2==0 else -1
        spread = (.92-.73*t**2 if not beech else .42+.51*sin(t*pi))
        q = p+np.array([s*spread*u(125,245),-u(65,min(210,p[1]-75))])
        d.line([tuple(p),tuple(q)],(79,85,53),6)
        for j in range(6 if beech else 10):
            f = (j+.9)/(6 if beech else 10)
            b = p+(q-p)*f
            a = u(-.76,.76) - .8 + (1 if j%2==0 else -.52)
            v = np.array([s*cos(a),sin(a)])
            e = b + v*u(39,97)
            e = np.clip(e,[50,58],[590,946])
            d.line([tuple(b),tuple(e)],(65,82,53),4)
            level = (.71+.34*t+.16*f)*u(.67,1.17)
            if beech:
                for k in range(7):
                    r0 = b+(e-b)*u(.19,.96)
                    ang = k*2.4+u(-.44,.44)
                    length = u(31,61)
                    leaf_end = r0+np.array([cos(ang),sin(ang)])*length
                    beech_leaf(d,r0,leaf_end,tint(tone,level*u(.71,1.35)),length*u(.25,.42),r)
            else:
                # Clumped sprays have distinct lit tips and short dark lateral needles.
                for k in range(38):
                    g = k/38
                    start = b+(e-b)*g
                    ang = a+(-1 if k%2 else 1)*u(.16,1.29)
                    end = start + np.array([s*cos(ang),sin(ang)])*u(10,39)*(1.-.3*g)
                    d.line([tuple(start),tuple(end)], tint(tone,level*u(.68,1.32)*(.87+.32*g)),r.randint(3,7))
    arr = np.asarray(im).copy()
    arr[:9,:,3]=arr[-9:,:,3]=arr[:,:9,3]=arr[:,-9:,3]=0
    nearest = distance_transform_edt(arr[:,:,3]<100,return_indices=True,return_distances=False)
    arr[:,:,:3] = arr[tuple(nearest)][:,:,:3]
    return Image.fromarray(arr)


def atlas(beech):
    out = Image.new('RGBA',(2048,2048))
    out.paste(bark_image(beech),(0,0))
    for tile in range(4):
        out.paste(foliage(beech,tile),(BARK+640*(tile%2),1024*(tile//2)))
    buf = BytesIO()
    out.save(buf,format='PNG')
    return buf.getvalue()


def axis(a):
    return np.array([cos(a),sin(a),0.]), np.array([-sin(a),cos(a),0.])


def wood(part,points,radii,sides,vstart=.97,vend=.05):
    # Each strip occupies the opaque panel on the left of the atlas.
    points = np.array(points)
    normals = unit(np.gradient(points,axis=0))
    side = np.eye(3)[np.argmin(abs(normals[0]))]
    rows = []
    for j,(p,z,radius) in enumerate(zip(points,normals,radii)):
        side = unit(side-z*np.dot(side,z))
        up = np.cross(z,side)
        row = []
        for k in range(sides+1):
            ang = k*2*pi/sides
            fluting = 1+.057*sin(5*ang+j*.3)+.02*cos(3*ang)
            v = p+radius*fluting*(cos(ang)*side+sin(ang)*up)
            row.append((v,(.006+.362*k/sides,vstart+(vend-vstart)*j/(len(points)-1))))
        rows.append(row)
    part.grid(rows,True)


def trunk(part,beech,lod):
    r = Random(609+beech)
    height = 1065 if beech else 1700
    if lod:
        heights = [-50,24,184,370,655,855,height] if beech else [-50,24,210,580,920,1320,height]
        radii = [26,21,18,16,11,7,.9] if beech else [26,21,18,16,14,9,.9]
    else:
        heights = [-50,0,17,50,115,240,370,510,680,801,935,height] if beech else [-50,0,17,50,115,240,400,605,885,1150,1495,height]
        radii = [26,25,22,19,18,17,15,13,10,8,5,.8] if beech else [26,25,22,19,18,17,16,15,13,10,6,.8]
    wood(part,[UP*z for z in heights],radii,6 if lod else 14)
    if lod: return
    for j in range(7):
        x,y = axis(j*2*pi/7+r.uniform(-.18,.18))
        s = r.uniform(.7,1.18)
        pts = [x*10+UP*35,x*19+UP*11,x*33+y*4-UP*2,x*(52*s)+y*6-UP*5,x*(77*s)+y*r.uniform(-9,11)-UP*16]
        wood(part,pts,[8,10,8,6,1.5],5,.98,.76)
    for i in range(7 if beech else 16):
        x,y = axis(i*2.4)
        p = UP*r.uniform(398 if beech else 567,470 if beech else 676)
        reach = r.uniform(20,29 if beech else 66)
        end = p+x*reach+y*r.uniform(-6,6)+UP*r.uniform(-17,11)
        wood(part,[p,end],[3.3,1.05],4,.99,.86)


def spray(part,base,step,side,bow,tile,steps,twist):
    # Curved noncoplanar sprays, no camera-facing planes.
    rows = []
    for k in range(steps+1):
        t = k/steps
        center = base + step*t+bow*sin(pi*t)
        wing = side + twist*(t-.5)
        edge = (.68+.32*sin(pi*t))*wing
        rows.append([(center+edge*sgn,((BARK+640*(tile%2)+(13 if sgn<0 else 627))/2048,
                                       (1024*(tile//2)+1009-993*t)/2048)) for sgn in [-1,1]])
    part.grid(rows,flip=True)


def spruce(part,lod):
    r = Random(1528)
    u = r.uniform
    count = 52 if lod else 96
    for i in range(count):
        t = i/(count-1)
        x,y = axis(2.39996*i+u(-.29,.29))
        z = 648 + 977*t + u(-10,10)
        p = UP*z
        reach = (216*(1.-t**1.48)+17)*u(.75,1.17)
        rise = (89*t**2 - 13 + u(-19,8))
        step = x*reach + UP*rise
        halfspan = (reach*.235+19)*(1.39 if lod else 1.)
        low = UP*(-18+19*t)+y*u(-12,12)
        tile = r.choice([0,2,3]) if t<.34 else r.choice([0,1,3])
        if not lod and i%2==0:
            wood(part,[p,p+step*.42+low*.96,p+step*.92+low*.25],[3.75,2.05,.45],3,.96,.24)
        spray(part,p,step,y*halfspan,low,tile,2 if lod else 3,UP*u(-47,47))
        if lod:
            spray(part,p,step,UP*(halfspan*.79),ZERO,tile,1,y*21)
        else:
            for sign in [-1,1]:
                b = p+step*.09+low*.28
                crossing = y*sign*(.39*halfspan)-UP*(.55*halfspan)
                spray(part,b+crossing*.49,step*.87,crossing,low*.7,(tile+sign)%4,2,y*u(-15,15))


def beech_crown(part,lod):
    for j in range(12):
        u = Random(2356+j).uniform
        x,y = axis(j*2.39996)
        t = j/11
        z = 384 + t*478
        p = UP*z
        length = (199+56*sin(pi*t)-122*t**3)*u(.85,1.13)*(1.12 if lod else 1.)
        reach = x*length + UP*(u(134,193)-50*t)
        bend = -UP*41+y*u(-63,63)
        hinge = p+reach*.47+bend
        end = p+reach
        wood(part,[p,hinge,end],[8.3,5,1.5],3 if lod else 6,.89,.25)
        for sign in [-1,1]:
            u = Random(64091+j*5+sign).uniform
            tip = end+y*sign*u(65,127)+UP*u(-67,86)-x*u(14,52)
            if not lod:
                wood(part,[hinge,tip],[4.,.84],4,.77,.23)
            for k in range(2 if lod else 4):
                a = sign*(k*1.67+u(0,.38))
                forward = x*cos(a)+y*sin(a)
                side = y*cos(a)-x*sin(a)
                base = hinge if k==0 else hinge*.47+tip*.53
                step = tip-base+forward*(65 if k!=0 else 24)+UP*u(22,87)
                if k==3:
                    base = hinge*.31+end*.69
                    step = x*76+side*32+UP*115
                if t>.83:
                    step[2] = min(step[2],1102-base[2])
                width = (124 if lod else 74)*u(.88,1.2)
                angle = k*1.22+.41
                wing = side*(width*cos(angle))+UP*(width*sin(angle))
                tile = (k+j+(1 if sign>0 else 0))%4
                spray(part,base,step,wing,UP*32,tile,1 if lod else 3,side*24)
                if not lod or k==0:
                    secondary = (UP*cos(angle)-side*sin(angle))*width*.82
                    spray(part,base,step+x*(63 if lod else 38),secondary,y*14,(tile+1)%4,1 if lod else 2,side*22)
    # Upper leader fans into smaller, brightly lit shoots above the large limbs.
    # The broad cross inclination gives coverage when seen from below on a descent.
    u = Random(536).uniform
    for j in range(8 if lod else 22):
        x,y = axis(j*2.4)
        angle = pi*j*.333
        side = y*cos(angle)+UP*sin(angle)
        base = UP*u(865,969)
        step = x*u(64,148)+UP*(u(1040,1090)-base[2])
        width = 96 if lod else 75
        spray(part,base,step,side*width,UP*13,j%3,1 if lod else 3,y*33)
        spray(part,base,step-x*28,(UP*cos(angle)-y*sin(angle))*width*.73,y*17,(j+1)%3,1 if lod else 2,UP*20)


def save(key,beech,lod,png,*,version='V01',geometry=None):
    material = key+'Tree'
    part = Part(key,material,mask=True,both=True)
    if geometry:
        geometry(part, lod)
    else:
        trunk(part,beech,lod)
        (beech_crown if beech else spruce)(part, lod)
    positions = gltf([v[0] for v in part.verts])/100
    uv = np.array([v[1] for v in part.verts])
    # Keep the low side of the larger distant sprays out of the camera envelope.
    crown = uv[:,0]>.375
    positions[crown,1] = np.maximum(positions[crown,1],3.8 if beech else 5.5)
    indices = np.array(part.tris)
    assert len(indices) <= (400 if lod else 3000)
    a,b,c = positions[indices].transpose(1,0,2)
    cross = np.cross(b-a,c-a)
    assert np.linalg.norm(cross,axis=1).min()>1e-7
    normals = np.zeros_like(positions)
    for col in indices.T:
        np.add.at(normals,col,cross)
    for a,b in part.seams:
        normals[a] = normals[b] = normals[a]+normals[b]
    canopy = uv[:,0]>.375
    normals = unit(normals)
    # Give bent cards a common volume response without disturbing the trunk.
    outward = unit(positions[canopy]*[1.,0.,1.]+[0.,1.,0.])
    normals[canopy] = unit(.31*normals[canopy]+.69*outward)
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

    name = f'SM_{key}_LOD{lod}'
    attrs = dict(POSITION=accessor(positions),NORMAL=accessor(normals),TEXCOORD_0=accessor(uv))
    primitive = dict(attributes=attrs,indices=accessor(indices.ravel(),True),material=0)
    image = dict(name=material+'_BaseColor',bufferView=view(png),mimeType='image/png')
    mat = dict(name=material,doubleSided=True,alphaMode='MASK',alphaCutoff=.33,
               pbrMetallicRoughness=dict(metallicFactor=0,roughnessFactor=.85,baseColorTexture=dict(index=0)))
    glb = dict(asset=dict(version='2.0',generator='Ridge Ride Alpine Flora'),
               scene=0,scenes=[dict(nodes=[0])],nodes=[dict(name=name,mesh=0)],
               meshes=[dict(name=name,primitives=[primitive])],materials=[mat],
               images=[image],textures=[dict(source=0)],accessors=accessors,bufferViews=views,
               buffers=[dict(byteLength=len(data))])
    doc = json.dumps(glb,separators=(',',':')).encode()
    doc += b' '*(-len(doc)%4)
    out = Path('Assets/Environment/Work')/key/version/'Export'
    out.mkdir(parents=True,exist_ok=True)
    with (out/(name+'.glb')).open('wb') as f:
        f.write(struct.pack('<4sIII4s',b'glTF',2,28+len(doc)+len(data),len(doc),b'JSON'))
        f.write(doc)
        f.write(struct.pack('<I4s',len(data),b'BIN'))
        f.write(data)
    print(name,len(indices),positions.min(0),positions.max(0))


if __name__ == '__main__':
    for tree,beech in [('H03',False),('H04',True)]:
        png = atlas(beech)
        for level in (0,1):
            save(tree,beech,level,png)

