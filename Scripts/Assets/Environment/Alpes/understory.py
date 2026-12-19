"""Rebuild Alpes K03 and J03 V02 using the approved V01 glTF schema.

Run at project root. Author in right-handed Z up cm. Export Y up metres.
"""
from io import BytesIO
import json
from math import cos, pi, sin
from pathlib import Path
from random import Random
import struct

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

from mesh import Part, gltf, unit, WORK
from woodland import branch, UP, axis
from wild_groundcover import tint, leaf, floor_tile


def frond(seed, warm=False):
    """Offset pinnae, individual pinnules, central rachis and finer veins."""
    r = Random(seed)
    u = r.uniform
    im = Image.new('RGBA',(640,1024))
    draw = ImageDraw.Draw(im)
    def stem(t):
        return np.array([320+18*sin(6*t)*t,1016-955*t])
    for i in range(33):
        draw.line([tuple(stem(i/33)),tuple(stem((i+1)/33))],(132,147,66),21-i//2)
    for i in range(35):
        t = .12+.84*i/35
        sign = (-1)**i
        a = stem(t)
        width = (1-t)**.63 * min(1,.63+3*t)*u(237,299)
        end = a+[sign*width,-u(56,104)*(1.3-t*.56)]
        if i in (4,25): end = a+(end-a)*.62
        n = int(width/19)+3
        color = tint((131,151,66) if warm else (75,130,74),(.76+.37*t)*u(.88,1.13))
        draw.line([tuple(a),tuple(end)],tint(color,1.24),8)
        for j in range(n):
            for side in [-1,1]:
                f = (j+.5+.15*side)/n
                p = a+f*(end-a)
                tip = p+np.array([sign*u(17,35),-13+side*u(21,33)])*(1.24-.48*f)*(.99-.33*t)
                leaf(draw,p,tip,u(8,13)*(1-.36*t),color,r)
    return im


def pad(im):
    """Dilate colours past the silhouette to keep alpha mips clean."""
    arr = np.array(im)
    arr[:7,:,3]=arr[-7:,:,3]=arr[:,:7,3]=arr[:,-7:,3]=0
    xy = distance_transform_edt(arr[:,:,3]<100,return_distances=False,return_indices=True)
    arr[:,:,:3] = arr[tuple(xy)][:,:,:3]
    return Image.fromarray(arr)


def make_image(key,original):
    if key=='K03':
        # Keep the original bark and two woody sprays.
        im = Image.open(BytesIO(original)).convert('RGBA')
        im.paste(pad(frond(307)), (768,1024))
        im.paste(pad(frond(421,True)), (1408,1024))
    else:
        im = Image.new('RGBA',(2048,2048))
        r = Random(275)
        rng = np.random.default_rng(419)
        for tile in range(3):
            image = Image.new('RGBA',(1024,1024))
            floor_tile(image,tile,r,rng)
            im.paste(pad(image) if tile else image,(tile%2*1024,tile//2*1024))
        im.paste(pad(frond(112).resize((1024,1024),Image.Resampling.LANCZOS)),(1024,1024))
    stream=BytesIO()
    im.save(stream,format='PNG',compress_level=3)
    return stream.getvalue()


def blade(part,p,delta,wing,arch,fold,tile,steps,split):
    # Cambered fronds taper in two planes. Their drooping tips roll away
    # from the stalk, keeping an open silhouette above the footprint.
    w = 640 if part.name=='K03Brush' else 1024
    rows=[]
    for i in range(steps+1):
        t=i/steps
        line = p+delta*t+arch*sin(t*pi)
        row = []
        for j in ((-1,0,1) if split else (-1,1)):
            pos = line + j*(wing*(.64+.36*sin(t*pi))+fold*(t-.47))
            pos -= UP*(abs(j)*sin(pi*t)*np.linalg.norm(wing)*.20)
            uv = ((2048-(2-tile%2)*w+w*.5+j*(w*.5-9))/2048,
                  (1024*(tile//2)+1016-t*1008)/2048)
            row.append((pos,uv))
        rows.append(row)
    part.grid(rows,flip=True)


def fern(part,point,span,count,angle,far):
    r=Random(int(1000*span))
    small = part.name=='J03Mat'
    u=r.uniform
    for i in range(count):
        x,y=axis(angle+i*2.39996+u(-.2,.2))
        t=(i+.1)/count
        base=point+x*span*.11
        delta=span*(x*(1-.69*t)+UP*(.30+.74*t)+y*u(-.14,.14))
        wing=span*(y*u(.23,.35)+UP*u(-.07,.07))
        arch=span*(UP*(.42-.22*t)-x*.09)
        if far and i%4==3: continue
        blade(part,base,delta,wing,arch,span*(x*.08+UP*u(-.23,.26)),
              3 if small or i%4==0 else 2,2 if far else 4,not far and not small)


def brush(far):
    m = Part('K03','K03Brush',True,True)
    r=Random(724)
    u=r.uniform
    path=[np.array([x,8*sin(x*.053),z]) for x,z in
          [(-147,-8),(-128,1),(-87,4),(-56,6),(-17,4),(29,1),(86,-2),(121,-6)]]
    branch(m,path,[8.1,8.,7.,6.2,5.,4.,3.,1.2],4 if far else 7,(.94,.15),.126)
    if not far:
        for i in range(8):
            p=path[i%5+1]
            a=p+np.array([u(14,26),(-1)**i*u(15,38),u(1,12)])
            b=a+np.array([u(13,35),(-1)**i*u(9,24),-a[2]-3])
            branch(m,[p,a,b],[2.46,1.61,.5],4,(.64,.19),.056)
            branch(m,[a,a+[16,-8,9]],[1.24,.47],3,(.53,.29),.032)
    r=Random(714)
    for i in range(7):
        x,y=axis(2.39996*i)
        root=np.array([-60.,28.,-12.]) if i<4 else np.array([34.,-24.,-9.])
        crown=root+x*u(22,44)+UP*(u(67,82) if i<4 else u(33,53))
        knee=(root+crown)*.5+y*u(-9,9)
        if not far or i%2==0:
            branch(m,[root,knee,crown],[1.35,.8,.3],3,(.49,.13),.036)
        for j in range(5):
            d,s=axis(j*2.39996+i*.78)
            p=knee+(crown-knee)*j*.20
            delta=d*u(18,38)+UP*u(18,34)
            wing=s*u(14,22)+UP*u(-11,11)
            if far and j%2: continue
            blade(m,p,delta,wing,UP*5,UP*13,(i+j)%2,2 if far else 3,False)
    for args in [([-96.,-24.,-6.],43,10,2.),([84.,27.,-6.],49,12,1.3),
                 ([7.,42.,-5.],31,8,.8)]:
        fern(m,np.array(args[0]),*args[1:],far)
    return m


def litter(far):
    m=Part('J03','J03Mat',True,True)
    r=Random(649)
    u=r.uniform
    for i,(cx,cy,bearing,length) in enumerate([(-26,18,.34,160),(52,-31,-.55,108)]):
        x,y=axis(bearing)
        path=[]
        for j in range(9):
            t=j/8
            p=np.array([cx,cy,-6.])+x*length*(t-.5)+y*(8*sin(t*3*pi)+u(-2,2))
            path.append(p+UP*(sin(t*pi)*(14-3*i)+u(-1,1)))
        branch(m,path,[5.5,5.,4.6,3.7,3.,2.6,2.,1.5,.58],4 if far else 7,(.97,.06),.21,True)
        for j in [1,3,4,6]:
            p=path[j]
            delta=y*(-1)**j*u(24,47)+x*u(11,30)-UP*(p[2]+4)
            mid=p+.41*delta+UP*u(1,4)+x*7
            if far and j<4: continue
            branch(m,[p,mid,p+.77*delta-x*4,p+delta],[2.52,1.89,.96,.42],3 if far else 5,(.28,.82),.155,True)
            if not far:
                branch(m,[mid,mid+x*11,p+delta+x*16],[1.64,.88,.23],3,(.42,.71),.103)
    r=Random(656)
    for i in range(12):
        x,y=axis(2.4*i)
        p=np.array([u(-90,90),u(-51,51),-2.])
        mid=p+x*22+y*u(-6,6)+UP*4
        if not far:
            branch(m,[p,mid,p+x*47],[1.18,.86,.3],3,(.51,.84),.05)
            branch(m,[mid,mid+y*14+x*12-UP*3],[.75,.36],3,(.54,.67),.046)
    r=Random(864)
    for i in range(35):
        x,y=axis(u(-pi,pi))
        a=i*2.39996
        p=np.array([cos(a)*u(5,97),sin(a)*u(5,65),0.])
        tile=1 if i%3==0 else 2
        w,h=u(18,35),u(15,28)
        z=u(2,4.8) if tile==1 else u(.8,2.3)
        if far and i%2: continue
        rows=[]
        for j in range(3):
            row=[]
            for k in range(3):
                pos=p+x*w*(k-1)+y*h*(j-1)+UP*(z if j==k==1 else -.47)
                row.append((pos,((tile%2+.014+.486*k)*.5,(tile//2+.986-.486*j)*.5)))
            rows.append(row)
        m.grid(rows)
    for p,span,count,a in [([-63.,9.,-4.],18,7,.3),([36.,-34.,-4.],14,6,1.)]:
        fern(m,np.array(p),span,count,a,far)
    return m


def write(key,builder,painter=make_image):
    source=WORK/key/'V01'/'Export'/f'SM_{key}.glb'
    blob=source.read_bytes()
    n=struct.unpack_from('<I',blob,12)[0]
    glb=json.loads(blob[20:20+n])
    image=glb['images'][0]
    imgview=glb['bufferViews'][image['bufferView']]
    begin=28+n+imgview.get('byteOffset',0)
    png=painter(key,blob[begin:begin+imgview['byteLength']])
    glb['materials'][0]['alphaCutoff']={'K03':.44,'J01':.51}.get(key,.46)
    prim=glb['meshes'][0]['primitives'][0]
    tri_count=0
    for far in (False,True):
        part=builder(far)
        name='SM_'+key+('_LOD1' if far else '')
        glb['nodes'][0]['name']=glb['meshes'][0]['name']=name
        assert glb['materials'][0]['name']==part.name
        pos=gltf([v[0] for v in part.verts])/100
        uv=np.array([v[1] for v in part.verts])
        faces=np.array(part.tris)
        assert 0<=uv.min()<=uv.max()<=1
        assert faces.max()<len(pos)<65535
        assert len(faces)<=1250
        if far:
            assert len(faces)<tri_count*.5
        tri_count=len(faces)
        if key=='K03':
            assert np.all((uv[faces,0]>.375).sum(1)%3==0)
        a,b,c=pos[faces].transpose(1,0,2)
        cross=np.cross(b-a,c-a)
        assert np.linalg.norm(cross,axis=1).min()>1e-7
        normal=np.zeros_like(pos)
        for idx in faces.T:
            np.add.at(normal,idx,cross)
        for a,b in part.seams:
            normal[a]=normal[b]=normal[a]+normal[b]
        normal=unit(normal)
        verts=(uv[:,0]>.375) if key=='K03' else (uv[:,0]>.5)&(uv[:,1]>.5)
        if key=='J01': verts=np.ones(len(uv),dtype=bool)
        if key=='J02': verts=(uv[:,0]>.04)|(uv[:,1]>.5)
        normal[verts]=unit(normal[verts]*.40+unit(pos[verts]*[.36,0,.36]+[0,1.,0])*.60)
        assert np.allclose(np.linalg.norm(normal,axis=1),1.)
        payload=bytearray()
        def append(view,data):
            glb['bufferViews'][view].update(byteOffset=len(payload),byteLength=len(data))
            payload.extend(data)
            payload.extend(bytes(-len(payload)%4))
        def replace(i,arr):
            acc=glb['accessors'][i]
            v=np.asarray(arr,dtype='<f4' if acc['componentType']==5126 else '<u2')
            assert np.isfinite(v).all()
            acc.update(count=len(v),min=np.atleast_1d(v.min(0)).tolist(),max=np.atleast_1d(v.max(0)).tolist())
            append(acc['bufferView'],v.tobytes())
        for attr,values in [('POSITION',pos),('NORMAL',normal),('TEXCOORD_0',uv)]:
            replace(prim['attributes'][attr],values)
        replace(prim['indices'],faces.ravel())
        append(image['bufferView'],png)
        glb['buffers'][0]['byteLength']=len(payload)
        doc=json.dumps(glb,separators=(',',':')).encode()
        doc+=b' '*(-len(doc)%4)
        out=WORK/key/'V02'/'Export'
        out.mkdir(parents=True,exist_ok=True)
        with (out/(name+'.glb')).open('wb') as f:
            f.write(struct.pack('<4sIII4s',b'glTF',2,28+len(doc)+len(payload),len(doc),b'JSON'))
            f.write(doc)
            f.write(struct.pack('<I4s',len(payload),b'BIN'))
            f.write(payload)
        print(name,len(pos),tri_count,pos.min(0),pos.max(0),np.ptp(pos,axis=0))


if __name__=='__main__':
    write('K03',brush)
    write('J03',litter)

