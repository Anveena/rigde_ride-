"""Near woodland geometry for the Alpes ridge. Run from Sports root.
Generated in right-handed cm Z-up, exported in glTF metres Y-up.
"""
import json
import struct
from pathlib import Path
from io import BytesIO
from random import Random
from math import pi, cos, sin

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, map_coordinates

from mesh import Part, gltf, unit
from canopy_trees import UP, axis, bark_image
from wild_groundcover import tint, leaf, grass_tile


def bark(kind):
    """Macroscopic plate, lichen and rain markings over fibrous bark.
    The bottom 4 m get the full height of this strip, separate from the crown.
    """
    seed = np.random.default_rng(2305+kind)
    pixels = np.array(bark_image(kind==2),dtype='f')
    y,x = np.indices(pixels.shape[:2],dtype='f')
    def noise(dx,dy):
        values = seed.normal(size=(round(2048/dy), round(768/dx))).astype('f')
        return map_coordinates(values,[y/dy,x/dx],order=1,mode='grid-wrap')
    fine = noise(5,9)
    x += 5*noise(19,18) + 12*noise(77,178)
    y += 15*noise(33,74) + 3*fine
    strain = noise(85,99)+.51*noise(21,44)+.23*noise(13,7)+.19*fine
    lichen = np.clip(2.8*(strain-.66),0,1)
    if kind==2:
        pixels *= [.81,.77,.76]
        pale = [174,171,153]
        lines = np.clip(noise(52,6)*.83-.93,0,1)
        pixels -= 52*lines[:,:,None]
    else:
        pixels *= [.94,1.,1.08]
        pale = [139,143,126]
        peeling = np.clip(.95-abs(noise(41,113)+.4*noise(15,37))*5,0,1)
        pixels += (16*np.roll(peeling,4,axis=1)-42*peeling)[:,:,None]
    pixels += (.65*lichen[:,:,None])*(pale+fine[:,:,None]*12-pixels)
    # Damp moss along the buttress flutes.
    dirt = np.clip(.17*strain+.16*noise(31,99)+(y-1640)/345,0,1)
    pixels += dirt[:,:,None]*([63,61,36]+noise(5,6)[:,:,None]*13-pixels)*.73
    return Image.fromarray(pixels.clip(10,238).astype('u1'))


def twig(kind,tile):
    """Build distinct flaring, broken and terminal shoots for one spray."""
    r = Random(kind*348+tile)
    u = r.uniform
    im = Image.new('RGBA',(640,1024))
    draw = ImageDraw.Draw(im)
    if kind==3 and tile==3:
        im2 = Image.new('RGBA',(1024,1024))
        grass_tile(im2,tile,r)
        im = im2.resize((640,1024),Image.Resampling.LANCZOS)
    else:
        pine = kind==1
        colors = ([(66,92,68),(52,84,67),(49,77,62),(83,103,66)] if pine else
                  [(79,113,70),(81,108,58),(95,129,65),(68,98,68)])
        color = colors[tile]
        count = 31 if pine else 17
        def stem(t):
            return np.array([320+26*sin(t*6)*t,1017-931*t])
        for j in range(20):
            draw.line([tuple(stem(j/20)),tuple(stem((j+1)/20))],(76,68,48),max(3,17-j))
        for i in range(count):
            t = .045+.91*(i+u(-.11,.11))/count
            delta = (-1 if i%2 else 1)
            start = stem(t)
            spread = (.97-.63*t*t if pine else .47+.54*sin(t*pi))
            if (i+tile)%7==0: spread *= .48
            end = start+[delta*spread*u(152,253),-u(46,176)]
            end = np.clip(end,[57,78],[583,923])
            draw.line([tuple(start),tuple(end)],(61,76,49),6)
            for j in range(9 if pine else 6):
                a = start+(end-start)*((j+.9)/(9 if pine else 6))
                angle = u(-1.4,.16)+(.48 if j%2 else -.52)
                q = np.array([delta*cos(angle),sin(angle)])
                b = np.clip(a+q*u(58,110),[58,55],[584,948])
                draw.line([tuple(a),tuple(b)],(68,81,51),5)
                tone = tint(color,(.72+t*.39)*u(.77,1.25))
                if pine:
                    for k in range(27):
                        p = a+(b-a)*(k/27)
                        beta = angle+(-1)**k*u(.35,1.24)
                        tip = p+np.array([delta*cos(beta),sin(beta)])*u(14,34)
                        draw.line([tuple(p),tuple(tip)],tint(tone,u(.69,1.28)+.007*k),r.randint(3,8))
                else:
                    for k in range(5):
                        p = a+(b-a)*u(.11,.98)
                        beta = 2.39996*k+angle
                        ln = u(37,74)
                        tip = p+np.array([cos(beta),sin(beta)])*ln
                        leaf(draw,p,tip,ln*u(.26,.44),tone,r)
    a = np.asarray(im).copy()
    a[:8,:,3]=a[-6:,:,3]=a[:,:8,3]=a[:,-8:,3]=0
    near = distance_transform_edt(a[:,:,3]<98,return_distances=False,return_indices=True)
    a[:,:,:3]=a[tuple(near)][:,:,:3]
    return Image.fromarray(a)


def atlas(kind):
    image = Image.new('RGBA',(2048,2048))
    image.paste(bark(kind),(0,0))
    for i in range(4):
        image.paste(twig(kind,i),(768+640*(i%2),1024*(i//2)))
    stream = BytesIO()
    image.save(stream,format='PNG')
    return stream.getvalue()


def branch(part,path,radii,sides,v=(.91,.09),span=.35,buried=False):
    path = np.asarray(path)
    axes = unit(np.gradient(path,axis=0))
    side = np.eye(3)[np.argmin(abs(axes[0]))]
    rows = []
    lengths = np.r_[0,np.cumsum(np.linalg.norm(np.diff(path,axis=0),axis=1))]
    for j,(p,z,r) in enumerate(zip(path,axes,radii)):
        side = unit(side-z*np.dot(side,z))
        edge = np.cross(z,side)
        row = []
        for k in range(sides+1):
            a = 2*pi*k/sides
            taper = 1+.024*cos(a*3-j*.13)+.052*sin(a*5+j*.16)
            pos = p+r*taper*(side*cos(a)+edge*sin(a))
            if buried and pos[2]<p[2]:
                pos[2] -= (p[2]-pos[2])*.73
            row.append((pos,(.008+span*k/sides,v[0]+(v[1]-v[0])*lengths[j]/lengths[-1])))
        rows.append(row)
    part.grid(rows,True)
    # Closed tips keep snapped ends from appearing hollow.
    if radii[-1]>1.5:
        part.cap([p[0] for p in rows[-1][:-1]],path[-1],False,.017,(.16,.39))


def foliage(part,base,end,wing,bow,twist,tile,cuts):
    rows=[]
    for j in range(cuts+1):
        t = j/cuts
        pos = base+(end-base)*t+bow*sin(pi*t)
        span = (wing+twist*(t-.5))*(.69+.31*sin(pi*t))
        rows.append([(pos+span*sign,((768+640*(tile%2)+(12 if sign<0 else 628))/2048,
                                      (1024*(tile//2)+1016-t*1002)/2048)) for sign in [-1,1]])
    part.grid(rows,flip=True)


def base_trunk(part,r,pine):
    u = r.uniform
    # Straight and centred through the riders' collision envelope.
    path = [UP*z for z in (-55,0,13,38,87,152,246,325,401)]
    if not pine:
        path[-1] += np.array([7.,3.,0.])
        path[-2] += np.array([2.,1.,0.])
    branch(part,path,[30,28,23,20,18.5,18,17,16,15],16,(.997,.024))
    for j in range(8):
        x,y = axis(j*pi/4+u(-.12,.12))
        span = u(51,113)
        path = [x*11+UP*34,x*20+UP*13,x*29+y*3+UP*2,
                x*(span*.68)+y*7-UP*1.5,x*span+y*u(-8,11)-UP*15]
        branch(part,path,[8,10,7.2,4.7,1.8],5,(.81,.988),.092,True)
        if j%2:
            p = path[2]
            branch(part,[p,p+x*9-y*10-UP*4,p+x*19-y*26-UP*16],[4.3,3.5,.88],4,(.79,.98),.062)


def conifer(part,r):
    u = r.uniform
    base_trunk(part,r,True)
    def center(z):
        t = max(0,(z-401)/1490)
        return np.array([28*t*t+12*sin(pi*t),-36*t,z])
    branch(part,[center(z) for z in (401,496,618,814,1030,1210,1450,1700,1891)],
           [15,14.7,14.3,13.6,12.2,10,8,4,.9],11,(.88,.04))
    # Dead whorls under a high live crown. Their breaks vary in length and height.
    for j in range(26):
        x,y = axis(2.39996*j)
        p = center(285+j*24+u(-12,12))
        step = x*u(18,38+j*2.7)+UP*u(-21,8)
        elbow = p+step*.52+y*3-UP*3
        branch(part,[p,elbow,p+step],[2.6,1.9,.92],4,(.87,.74),.042)
        if j%3==1:
            branch(part,[elbow,p+step+y*16-UP*8],[1.4,.41],3,(.75,.64),.026)
    for j in range(77):
        t = j/76
        x,y = axis(j*2.39996+u(-.32,.32))
        z = 864+951*t+u(-16,14)
        p = center(z)
        stretch = (1.-t**1.52)*207+24
        if j%12==1: stretch *= .56
        length = stretch*u(.72,1.22)
        delta = x*length+UP*(-34+119*t*t+u(-20,7))
        bow = -UP*(32-25*t)+y*u(-13,13)
        knee = p+delta*.47+bow
        end = p+delta
        half = 17+.233*length
        tile = r.choice([0,1,2]) if t<.55 else r.choice([0,1,3])
        branch(part,[p,knee,end],[3.55-1.6*t,1.53,.52],3,(.79,.31),.047)
        foliage(part,p,end,y*half,bow,UP*u(-28,38),tile,3)
        # Lateral shoots hang free at their ends; younger tips turn upward.
        for sign in [-1,1]:
            start = knee*.83+p*.17
            tip = end-delta*u(.03,.26)+sign*y*(.66*half)+UP*(-53+69*t)
            wing = (y*sign*.52-UP*.67)*half
            foliage(part,start,tip,wing,UP*6+sign*y*8,x*18,(tile+sign)%4,2)
            if j%2==0:
                foliage(part,p*.65+knee*.35,knee+y*sign*half-UP*(63-45*t),x*.51*half,y*11,UP*25,tile,2)


def hardwood(part,r):
    u = r.uniform
    base_trunk(part,r,False)
    fork = np.array([7.,3.,401.])
    # Asymmetrical codominant leaders, one fork leaning out from the uphill side.
    for j,(dx,dy,z) in enumerate([(99,-61,1155),(-164,56,1054),(8,219,863),(186,110,794),(-38,-201,874)]):
        v = np.array([dx,dy,z])-fork
        x,y = axis(np.arctan2(dy,dx))
        joins = [fork,fork+v*.22-x*12+y*18,fork+v*.46+y*9,fork+v*.69-y*23,fork+v*.93]
        branch(part,joins,[12 if j==0 else 9.2,8.5,6.3,4.,1.2],8,(.87,.04),.248)
        for k in range(6):
            p = joins[1+k//2]+(joins[2+k//2]-joins[1+k//2])*(.07 if k%2==0 else .59)
            angle = (-1)**k*u(.36,1.4)
            direction = x*cos(angle)+y*sin(angle)
            lateral = y*cos(angle)-x*sin(angle)
            delta = direction*u(82,176)+UP*u(50,133)
            elbow = p+delta*.46-UP*24+lateral*u(-18,19)
            branch(part,[p,elbow,p+delta],[4.7,3.3,.95],4,(.71,.21),.073)
            for n in range(3):
                tip = p+delta+lateral*(n-1)*u(32,88)+UP*u(-43,63)-direction*u(1,28)
                sprig = elbow+(p+delta-elbow)*(.18 if n!=1 else .61)
                branch(part,[sprig,tip],[2.15,.55],3,(.68,.46),.038)
                sweep = lateral*u(-44,44)+UP*u(18,68)+direction*u(31,97)
                radius = u(44,78)
                tilt = u(-.88,.88)
                broad = lateral*cos(tilt)+UP*sin(tilt)
                vertical = UP*cos(tilt)-lateral*sin(tilt)
                start = sprig*.54+tip*.46
                tile = (j+n+k)%4
                foliage(part,start,tip+sweep,broad*radius,UP*22,vertical*31,tile,3)
                foliage(part,sprig,tip+sweep*.69,vertical*radius*.87,lateral*22,broad*38,(tile+1)%4,2)
                foliage(part,tip-.35*delta,tip+UP*43-lateral*43,direction*radius*.73,UP*15,lateral*29,(tile+2)%4,2)
    # A few lower shoots break up the empty shaft at the crown transition.
    for i in range(7):
        x,y = axis(i*2.4)
        p = UP*u(373,410)
        q = p+x*u(75,123)+UP*u(42,148)
        branch(part,[p,p*.51+q*.49-UP*31,q],[4,3,.86],5,(.71,.47),.052)
        foliage(part,p*.51+q*.49-UP*31,q+x*59,y*49,UP*31,UP*22,i%4,3)
        foliage(part,q-x*19,q+x*53+y*44,UP*44,x*13,y*24,(i+1)%4,2)
    # A crooked inner leader fills the saddle between the two tall forks.
    heel = fork + (np.array([99.,-61.,1155.])-fork)*.46 + axis(np.arctan2(-61,99))[1]*9
    knuckle = np.array([-22.,-44.,944.])
    peak = np.array([-48.,-76.,1096.])
    branch(part,[heel,knuckle,peak],[5.4,3.6,1.1],6,(.66,.17),.13)
    for j in range(14):
        x,y = axis(2.39996*j)
        p = knuckle+(peak-knuckle)*j/14
        q = p+x*u(42,118)+UP*u(16,76)
        branch(part,[p,q],[1.88,.42],3,(.67,.28),.06)
        foliage(part,p,q+x*43,y*66,UP*33,UP*39,j%4,3)
        foliage(part,p+UP*4,q+y*57,UP*62,x*14,y*39,(j+1)%4,2)


def windfall(part,r):
    u = r.uniform
    # Decaying branch along grade with snapped twigs and two asymmetrical saplings.
    path = [np.array([x,8*sin(x*.053),z]) for x,z in
            [(-152,-8),(-128,1),(-87,4),(-56,6),(-17,4),(29,1),(86,-2),(127,-6)]]
    branch(part,path,[9.,8.,7.,6.2,5.,4.,3.,1.2],8,(.94,.15),.126)
    for j in range(13):
        p = path[j%5+1]
        side = (-1)**j
        a = p+np.array([u(14,32),side*u(21,39),u(-4,14)])
        b = a+np.array([u(23,57),side*u(13,37),-a[2]-4])
        branch(part,[p,a,b],[2.72,1.91,.73],4,(.64,.19),.056)
        branch(part,[a,a+np.array([u(13,32),-side*14,u(-4,21)])],[1.56,.81],3,(.78,.55),.041)
    for j in range(10):
        x,y = axis(j*2.39996)
        root = np.array([u(-118,-38),u(16,47),-14.]) if j<6 else np.array([u(21,86),u(-46,-9),-13.])
        top = root+x*u(25,48)+UP*(u(57,94) if j<6 else u(32,61))
        knee = .59*root+.41*top+y*u(-12,17)
        branch(part,[root,knee,top],[1.44,.87,.24],4,(.71,.51),.052)
        for k in range(5):
            direction,side = axis(k*2.39996+j)
            base = knee+(top-knee)*k*.2
            end = base+direction*u(21,44)+UP*u(12,37)
            foliage(part,base,end,side*u(12,26)+UP*u(-11,11),UP*7,UP*u(-8,8),k%3,3)
    for j in range(65):
        x,y = axis(j*2.39996)
        p = np.array([u(-137,134),u(-63,63),-8.])
        foliage(part,p,p+x*u(7,22)+UP*u(19,39),y*u(9,17),UP*4,x*6,3,2)


def save(key,kind,builder,far=False,*,version='V01',painter=atlas):
    material = key+('Brush' if kind==3 else 'Tree')
    part = Part(key,material,mask=True,both=True)
    builder(part,Random(52933+kind))
    positions = gltf([v[0] for v in part.verts])/100
    uv = np.array([v[1] for v in part.verts])
    indices = np.array(part.tris)
    assert len(indices)<=5200
    assert np.all((np.max(uv[indices,0],axis=1)<.375)|(np.min(uv[indices,0],axis=1)>.375))
    if far:
        # Read the shipping near atlas verbatim, so a later texture revision
        # cannot accidentally introduce a mismatch across the LOD transition.
        src = Path('Assets/Environment/Work')/key/version/'Export'/f'SM_{key}.glb'
        data0 = src.read_bytes()
        n = struct.unpack_from('<I',data0,12)[0]
        glb0 = json.loads(data0[20:n+20])
        image0 = glb0['images'][0]
        assert image0['name']==material+'_BaseColor'
        section = glb0['bufferViews'][image0['bufferView']]
        begin = 28+n+section.get('byteOffset',0)
        png = data0[begin:begin+section['byteLength']]
    else:
        png = painter(kind)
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
    outward = unit(positions[canopy]*[1.,0.,1.]+[0.,1.91 if kind==3 else 1.,0.])
    normals[canopy] = unit(.41*normals[canopy]+.59*outward)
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

    name = 'SM_'+key+('_LOD1' if far else '')
    attrs = dict(POSITION=accessor(positions),NORMAL=accessor(normals),TEXCOORD_0=accessor(uv))
    primitive = dict(attributes=attrs,indices=accessor(indices.ravel(),True),material=0)
    image = dict(name=material+'_BaseColor',bufferView=view(png),mimeType='image/png')
    mat = dict(name=material,doubleSided=True,alphaMode='MASK',alphaCutoff=.44 if kind==3 else .47,
               pbrMetallicRoughness=dict(metallicFactor=0,roughnessFactor=.9,baseColorTexture=dict(index=0)))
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
    print(name,len(indices),positions.min(0),positions.max(0),positions[canopy,1].min())


if __name__ == '__main__':
    save('K01',1,conifer)
    save('K02',2,hardwood)
    save('K03',3,windfall)
