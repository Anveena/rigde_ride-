"""Alpes ground cover. Run at project root with NumPy, Pillow and SciPy.
All geometry in cm, +Z up until serialization. The patch origin sits on grade.
"""
from io import BytesIO
import json
from math import cos, sin, pi, sqrt
from pathlib import Path
from random import Random
import struct

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, map_coordinates
from mesh import Part, unit, gltf
from field_flora import tint
from canopy_trees import axis, UP


def panicle(d,base,tip,col,r):
    u = r.uniform
    v = tip-base
    d.line([tuple(base),tuple(tip)],tint(col,.77),6)
    for i in range(16):
        t = .66+i*.02
        x = base+t*v
        y = x+[(-1)**i*u(9,31)*(1-t)*3,-u(20,46)]
        d.line([tuple(x),tuple(y)],tint(col,u(.6,1.05)),4)
        p = y+[(-1)**i*3,-14]
        d.line([tuple(y),tuple(p)],tint(col,u(.93,1.24)),8)


def grass_tile(im,tile,r):
    # Weathered hay scattered through fresher grass. Each blade has its own bend,
    # width, lighting and folded midsection, including the short foreground growth.
    d = ImageDraw.Draw(im)
    u = r.uniform
    pal = [(62,94,59),(84,108,63),(84,102,72),(91,113,63)]
    if tile==2:
        for j in range(6):
            x = u(115,917)
            panicle(d,np.array([x,1030]),np.array([x+u(-83,84),u(62,318)]),(168,151,100),r)
    for j in range(59):
        x = u(92,914)
        lean = u(-163,166)+(x-510)*.33
        end = max(17,min(1008,x+lean))
        h = u(251,921)-(157 if tile==2 else 0)
        h *= 1-.23*abs((x-510)/512)
        bend = max(-105,min(105,lean*u(.08,.43)))
        rise = u(0,143)
        tone = tint(pal[tile],u(.72,1.29))
        wide = u(6,15)
        if r.random()<.15:
            tone = tint((141,128,80),u(.61,1.16))
            wide *= .72
        path = []
        for i in range(13):
            f = i/12
            path.append(np.array([x+(end-x)*f-bend*sin(pi*f),1033-f*h-rise*sin(pi*f)]))
        for i in range(12):
            a,b = path[i:i+2]
            side = unit(np.array([a[1]-b[1], b[0]-a[0]]))
            for s in [-1,1]:
                l = a+side*s*wide*(1.-(i/12)**1.7)
                m = b+side*s*wide*(1.-((i+1)/12)**1.7)
                d.polygon([tuple(v) for v in (a,b,m,l)],tint(tone,(.78+.032*i)*(1+s*.13)))
        d.line([tuple(p) for p in path],tint(tone,1.18),2)
    if tile==3:
        # Several low dicots interrupt the parallel grass blades.
        for j in range(2):
            x = u(235,782)
            stem = np.array([x,1029])
            top = np.array([x+u(-129,129),u(300,540)])
            d.line([tuple(stem),tuple(top)],(96,107,60),7)
            for k in range(9):
                p = stem+(top-stem)*(.1*k+.16)
                leaf(d,p,p+[(-1)**k*u(85,162),-u(37,112)],u(24,48),(79,109,61),r)


def leaf(d,a,b,w,col,r):
    v = b-a
    side = unit(np.array([-v[1],v[0]]))
    tone = tint(col,r.uniform(.73,1.26))
    bend = r.uniform(-.48,.48)*w
    spine = [a+t*v+side*bend*sin(t*pi) for t in np.linspace(0,1,21)]
    for s in [-1,1]:
        edges = []
        for j,p in enumerate(spine):
            t = j/20
            radius = w*(sin(t*pi)**.72)*(1.25-.52*t)*(.96+.04*(-1)**j)
            edges.append(tuple(p+side*s*radius))
        d.polygon([tuple(p) for p in spine]+edges[::-1],tint(tone,1+s*.11))
        for j in range(2,16,3):
            d.line([tuple(spine[j]),edges[j+3]],tint(tone,1.17+s*.06),2)
    d.line([tuple(p) for p in spine],tint(tone,1.29),3)


def thicket_tile(im,tile,r):
    d = ImageDraw.Draw(im)
    u = r.uniform
    tone = [(51,86,51),(68,100,56),(54,92,61)][tile]
    # Sprays of oval opposed leaves on staggered woody side stems.
    base = np.array([511,1042])
    delta = np.array([u(-155,155),-888])
    d.line([tuple(base),tuple(base+delta)],(88,77,46),12)
    for i in range(12):
        f = .14+i*.071
        start = base+f*delta
        span = (1.09-.52*f)*u(254,386)
        end = start+[span*(-1)**i,-u(63,191)]
        end = np.clip(end,[117,128],[884,870])
        d.line([tuple(start),tuple(end)],tint(tone,.83),7)
        for j in range(6):
            a = start+(end-start)*(.17+.163*j)
            angle = (-1)**j*u(.34,1.4)-.36
            length = u(68,144)
            b = a+length*np.array([cos(angle)*(-1)**i,sin(angle)])
            b = np.clip(b,[55,41],[969,959])
            leaf(d,a,b,length*u(.26,.45),tint(tone,.88+.36*f),r)


def atlas(key):
    rng = np.random.default_rng(831)
    r = Random(444)
    image = Image.new('RGBA',(1024,1024))
    for tile in range(4):
        im = Image.new('RGBA',(1024,1024))
        if key=='J03':
            floor_tile(im,tile,r,rng)
        elif key=='J02' and tile!=3:
            thicket_tile(im,tile,r)
        else:
            grass_tile(im,tile,r)
        a = np.asarray(im.resize((512,512),Image.Resampling.LANCZOS)).copy()
        if not (key=='J03' and tile==0):
            a[:6,:,3]=a[-6:,:,3]=a[:,:6,3]=a[:,-6:,3]=0
        if key!='J03':
            shade = np.interp(np.arange(512),[0,182,421,511],[1.09,1,.76,.61])
            a[:,:,:3] = (a[:,:,:3]*shade[:,None,None]).clip(0,255)
        if key=='J02' and tile==0:
            # Bark strip outside the area sampled by foliage.
            a[:,:42,3] = 255
            a[:,:42,:3] = (rng.normal(0,6,(512,42,1))+rng.normal(0,10,(1,42,1))+[84,70,53]).clip(0,255)
        near = distance_transform_edt(a[:,:,3]<95,return_distances=False,return_indices=True)
        a[:,:,:3] = (a[tuple(near)][:,:,:3]+rng.normal(0,3,(512,512,1))).clip(0,255)
        image.paste(Image.fromarray(a),(tile%2*512,tile//2*512))
    stream = BytesIO()
    image.save(stream,format='PNG')
    return stream.getvalue()


def spray(part,start,end,span,bend,twist,tile,steps):
    rows = []
    for j in range(steps+1):
        t = j/steps
        p = start+(end-start)*t+bend*sin(pi*t)
        side = (span+twist*t)*(.86+.14*sin(t*pi))
        left = .105 if tile==0 and part.name=='J02Mat' else .014
        rows.append([(p+side*s,((tile%2+(left if s<0 else .986))*.5,(tile//2+.986-.972*t)*.5)) for s in [-1,1]])
    part.grid(rows,flip=True)


def grass(part,r,base,height,width,tile):
    u = r.uniform
    rad,side = axis(u(0,2*pi))
    end = base+rad*(height*u(.08,.53))+UP*(height+8)+np.array([6.,2.,0.])
    spray(part,base,end,side*(width/2),UP*u(1,6)-rad*u(1,7),
          UP*u(-5,5)+rad*u(-6,6),tile,2 if height<38 else 3)


def meadow(part):
    r = Random(38974)
    u = r.uniform
    for i in range(217):
        # A windy ridge of tall stems and a lighter irregular skirt.
        t = (i+.5)/217
        a = 2.39996*i+u(-.16,.16)
        radius = t**.61*(1+.085*sin(a*3)+.073*cos(a*5))
        x,y = radius*118*cos(a),radius*85*sin(a)
        h = .44+.35*sin(.047*x-.042*y)+.24*sin(.073*y)+u(-.21,.21)
        height = 15+(1-.68*t*t)*(14+h*18)
        tile = r.choice([0,0,1,1,3,2])
        if tile==2 and t<.72: height += 9
        grass(part,r,np.array([x,y,-8.]),min(51,height),u(23,41)*(1-.35*t),tile)


def wood(part,path,radii,sides,v0=.45,v1=.03):
    z = unit(np.gradient(path,axis=0))
    d = np.eye(3)[np.argmin(abs(z[0]))]
    rows = []
    bark = .426 if part.name=='J03Mat' else .03
    for j,(p,v,rad) in enumerate(zip(path,z,radii)):
        d = unit(d-v*np.dot(v,d))
        w = np.cross(v,d)
        row = []
        for i in range(sides+1):
            t = i/sides
            a = 2*pi*t
            row.append((p+rad*(d*cos(a)+w*sin(a)),(.006+bark*t,v0+(v1-v0)*j/(len(path)-1))))
        rows.append(row)
    part.grid(rows,True)


def shrub(part):
    r = Random(21635)
    u = r.uniform
    for j in range(14):
        # Irregular spacing and different branch ages break the domed silhouette.
        angle = j*2.39996
        rad,side = axis(angle)
        base = np.array([u(-42,37),u(-22,22),-11.])
        height = u(66,108)-.39*base[0]
        top = base + rad*u(24,47) + UP*height
        knee = .45*top+.55*base + side*u(-12,12)
        wood(part,[base,knee,top],[1.52,.93,.38],4)
        for k in range(5):
            t = k*.21+.08
            p = knee*(1-t)+top*t
            out,left = axis(angle+1.86*k)
            tip = p+out*u(26,54)+UP*(u(8,32)+18*t)
            if k%2==0:
                wood(part,[p,tip],[.68,.12],3)
            phase = u(-.98,.98)
            span = u(14,25)*(left*cos(phase)+UP*sin(phase))
            spray(part,p,tip,span,UP*u(2,9),left*u(-5,5)+UP*u(-8,8),r.randrange(3),3)
    for i in range(61):
        a = i*2.39996
        f = sqrt((i+1)/61)
        b = np.array([cos(a)*f*87,sin(a)*f*68,-8.])
        grass(part,r,b,u(21,65),u(28,48),3)


def floor_tile(im,tile,r,rng):
    d = ImageDraw.Draw(im)
    u = r.uniform
    y,x = np.indices((1024,1024),dtype='f')

    def noise(pitch, vertical=None):
        dy = pitch if vertical is None else vertical
        values = rng.normal(size=(round(1024/dy),round(1024/pitch))).astype('f')
        return map_coordinates(values,[y/dy,x/pitch],order=1,mode='grid-wrap')

    if tile==0:
        # Exposed pale sapwood along the left half, cooler shaded bark on the right.
        x += 9*noise(63,172) + 3*noise(27,48) + 1.5*noise(10,26)
        grain = 11*noise(15,83) + 6*noise(8,37) + 7*noise(4,18)
        knots = np.abs(noise(19,92)+.26*noise(9,16))
        grain -= 30*np.clip(1-knots*6,0,1)
        grain += 7*noise(2,3)+10*noise(74)
        color = np.where((x<486)[:,:,None],[149,124,96],[87,72,57])
        im.paste(Image.fromarray((grain[:,:,None]+color).clip(0,230).astype('u1')))
        return

    # Eroded, feathered islands without a straight decal outline.
    radial = np.hypot(x-507,y-496)/445
    weather = noise(141)+.5*noise(52)+.39*noise(21)+.24*noise(12)+.2*noise(4)
    if tile==1:
        growth = (.64-radial+.23*weather+.081*noise(4)+.087*noise(2))
        rise = noise(31)+noise(12)+noise(7)*.9+.86*noise(4)
        color = (rise*10+weather*8+noise(2)*5)[:,:,None]+[72,79,41]
        color += np.clip((weather+.61*noise(6))[:,:,None],-.6,1)*[14,22,1]
        pixels = np.dstack((color,255*np.clip(growth*6,0,1)))
        im.paste(Image.fromarray(pixels.clip(0,255).astype('u1')))
        for i in range(1400):
            px,py = r.randrange(30,995),r.randrange(30,995)
            if growth[py,px]<.04: continue
            c = tint((123,120,60),u(.74,1.24))
            d.line([(px,py),(px+u(-6,6),py-u(4,9))],c,r.randint(1,5))
    elif tile==2:
        mulch = (.58-radial+.21*weather+.22*noise(4))
        grain = noise(52)*7+noise(13)*10+noise(5)*6+noise(2)*11
        im.paste(Image.fromarray(np.dstack((grain+73,grain+52,grain+38,
                   np.clip(mulch*4,0,1)*201)).clip(0,255).astype('u1')))
    for _ in range([0,64,825,262][tile]):
        # The slanted pairs of pine needles lie at all angles.
        a = u(0,pi*2)
        radius = 421*u(.07,1)**.67
        p = np.array([512+cos(a)*radius,512+sin(a)*radius])
        tilt = u(0,pi*2)
        tone = tint(r.choice([(114,79,44),(155,113,63),(92,61,33),(190,151,101)]),u(.73,1.08))
        for side in [-1,1]:
            direction = tilt+side*u(.08,.24)
            end = p+np.array([cos(direction),sin(direction)])*u(49,151)
            mid = .55*p+.45*end+np.array([u(-10,10),u(-10,10)])
            d.line([tuple(p),tuple(mid),tuple(end)],tint(tone,.66),7)
            d.line([tuple(p),tuple(mid),tuple(end)],tone,r.randint(3,5))
    for _ in range([0,3,16,10][tile]):
        a = u(0,pi*2)
        radius = u(36,357)
        p = np.array([512,512])+radius*np.array([cos(a),sin(a)])
        ang = u(0,pi*2)
        vec = np.array([cos(ang),sin(ang)])*u(53,136)
        leaf(d,p,p+vec,u(19,50),r.choice([(134,100,52),(130,73,31),(100,70,40)]),r)


def debris(part):
    r = Random(5196)
    u = r.uniform

    def limb(path,radii,sides,bleached):
        start = len(part.verts)
        wood(part,path,radii,sides,.47,.022)
        for i in range(start,len(part.verts)):
            p,(uu,vv) = part.verts[i]
            part.verts[i] = (p,(.017+uu*.44+(.0 if bleached else .235),vv))

    # Two partly buried, arching roots and their tapered forks.
    for j,(cx,cy,bearing,length) in enumerate([(-25,21,.39,151),(47,-25,-.78,114)]):
        direction,side = axis(bearing)
        path = []
        for i in range(9):
            t = i/8
            p = np.array([cx,cy,-4.8]) + direction*(t-.5)*length
            p += side*(6*sin(t*3*pi)+u(-2,2)) + UP*(sin(pi*t)*(13.-j*3)+u(-.7,.7))
            path.append(p)
        limb(path,[5.2,4.7,4.1,3.6,2.8,2.65,2.,1.43,.55],6,True)
        for i in [2,4,5]:
            origin = path[i]
            delta = side*r.choice([-1,1])*u(21,46)+direction*u(8,36)-UP*(origin[2]+2.7)
            fork = []
            for k in range(5):
                bend = sin(pi*k/4)
                fork.append(origin+delta*(k/4)+direction*u(-6,6)*bend+UP*2*bend)
            limb(fork,[2.05,1.74,1.33,.87,.32],4,i==2)

    # Small branch litter, almost horizontal, with each end touching earth.
    for j in range(14):
        a = 2.39996*j
        center = np.array([cos(a)*u(27,96),sin(a)*u(26,65),0])
        x,y = axis(u(-pi,pi))
        length = u(27,77)
        p = center-.5*x*length-UP*u(.5,1.5)
        q = center+.5*x*length-UP*.85
        mid = center-x*.13*length+UP*u(1,3.8)+y*u(-5,5)
        bend = center+x*.18*length+UP*u(.82,2.3)+y*u(-3,3)
        limb([p,mid,bend,q],[1.42,1.,.73,.37],3,j%3==2)
        limb([mid,mid+x*7+y*8,bend+y*u(11,22)-UP*2],[.79,.54,.24],3,j%3==2)

    # Fragmented, low crowns on an uneven 3x3 lattice. The boundary of each
    # tuft returns below the soil for soft intersections on slightly uneven ground.
    for i in range(43):
        x,y = axis(u(0,pi*2))
        a = i*2.39996
        p = np.array([cos(a)*u(8,111),sin(a)*u(5,73),0.])
        tile = r.choice((1,2,2,3,3)) if i<33 else (1 if i%2 else 2)
        if i>=33: p *= .68
        width = u(16,30)
        depth = u(13,27)
        ht = u(2.5,5.6) if tile==1 else u(1.1,2.7)
        rows = []
        for j in range(3):
            row = []
            for k in range(3):
                z = ht if j==k==1 else -.62 if j!=1 and k!=1 else .35
                pos = p + x*width*(k-1) + y*depth*(j-1) + UP*z
                row.append((pos,((tile%2+.014+.486*k)*.5,(tile//2+.986-.486*j)*.5)))
            rows.append(row)
        part.grid(rows)


def save(key,builder):
    material = key+'Mat'
    part = Part(key,material,mask=True,both=True)
    builder(part)
    positions = gltf([v[0] for v in part.verts])/100
    uv = np.array([v[1] for v in part.verts])
    indices = np.array(part.tris)
    assert 600 <= len(indices) <= 1250
    a,b,c = positions[indices].transpose(1,0,2)
    cross = np.cross(b-a,c-a)
    assert np.linalg.norm(cross,axis=1).min()>1e-7
    normals = np.zeros_like(positions)
    for col in indices.T:
        np.add.at(normals,col,cross)
    for a,b in part.seams:
        normals[a] = normals[b] = normals[a]+normals[b]
    normals = unit(normals)
    if key!='J03':
        # Blend from a terrain-facing normal into soft per-spray lighting.
        foliage = (uv[:,0]>.04)|(uv[:,1]>.5) if key=='J02' else np.ones(len(uv),dtype=bool)
        normals[foliage] = unit(.42*normals[foliage]+[0,.72,0])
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
    image = dict(name=material+'_BaseColor',bufferView=view(atlas(key)),mimeType='image/png')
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
    save('J01',meadow)
    save('J02',shrub)
    save('J03',debris)
