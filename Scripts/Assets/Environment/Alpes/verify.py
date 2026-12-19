"""Read back the actual GLB bytes. Draw dimension and proxy projections in UE cm."""
import io
import json
import struct
import hashlib
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from mesh import WORK, site, write_json, ROW

LIMIT = {'A01':[9000,3000,550], 'A02':[12000,4000,800], 'B01':[8000,2000,320,4],
         'C01':[3000,1000,200], 'C02':[6000,2000,400], 'D01':[80,40,4],
         'D02':[600,200,50], 'E01':[2]}
SOLID = {'A02':(94,245), 'B01':(18,668), 'C02':(84,336)}
LINE = {'A01':(74,54.02,52), 'C01':(72,72,65), 'D01':(79,79,22)}


def read(file, anchors):
    buf = file.read_bytes()
    magic, version, size, length, tag = struct.unpack_from('<4sIII4s',buf)
    assert (magic,version,size,tag)==(b'glTF',2,len(buf),b'JSON')
    doc = json.loads(buf[20:20+length])
    def view(i):
        v=doc['bufferViews'][i]
        off=28+length+v['byteOffset']
        return buf[off:off+v['byteLength']]
    def array(i):
        a=doc['accessors'][i]
        return np.frombuffer(view(a['bufferView']),'<u2' if a['componentType']==5123 else '<f4').reshape(a['count'],-1)
    nodes=doc['nodes']
    assert nodes[0]['children']==list(range(1,len(nodes)))
    assert all(n.get('scale',[1]*3)==[1]*3 and 'matrix' not in n and 'rotation' not in n for n in nodes)
    xyz={n['name']:np.array(n['translation'])[[0,2,1]]*100 for n in nodes[1:]}
    assert xyz.keys()==anchors.keys() and all(np.allclose(xyz[k],v,atol=1e-5) for k,v in anchors.items())
    mats=doc['materials']
    assert len(mats)<=2
    maps={}
    for img in doc['images']:
        with Image.open(io.BytesIO(view(img['bufferView']))) as im:
            maps[img['name']]=im.size
            im.verify()
    faces=[]
    for primitive in doc['meshes'][0]['primitives']:
        attrs=primitive['attributes']
        pos=array(attrs['POSITION'])[:,[0,2,1]]*100
        idx=array(primitive['indices']).reshape(-1,3)
        norm=array(attrs['NORMAL'])
        assert np.allclose(np.linalg.norm(norm,axis=1),1,atol=1e-5)
        assert np.isfinite(array(attrs['TEXCOORD_0'])).all()
        assert idx.max()<len(pos) and np.isfinite(pos).all()
        tri=pos[idx]
        a,b,c=tri.transpose(1,0,2)
        assert (np.linalg.norm(np.cross(b-a,c-a),axis=1)>1e-9).all()
        faces.extend(tri)
    points=np.array(faces).reshape(-1,3)
    out=dict(sha256=hashlib.sha256(buf).hexdigest(),triangles=len(faces),slots=len(mats),textures=maps,
             min_cm=points.min(0).tolist(),max_cm=points.max(0).tolist())
    return out,xyz,np.array(faces)


def overlay(path,key,faces,xyz):
    image=Image.new('RGB',(1600,1000),'#10202b')
    draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('arial.ttf',27)
    pts=faces.reshape(-1,3)
    delta=np.ptp(pts,axis=0)
    draw.text((46,32),key+'    /    UE cm      X    %.2f       Y    %.2f       Z    %.2f'%tuple(delta),font=font)
    draw.text((46,910),'CYAN   mesh      /      GOLD   anchors or ground      /      CORAL   gameplay reference',font=font)
    for col in range(2):
        axes=[0,2] if col==0 else [0,1]
        draw.text((55+col*790,108),['PROFILE    X Z','PLAN    X Y'][col],font=font)
        lo,hi=pts[:,axes].min(0),pts[:,axes].max(0)
        if key in LINE:
            r=LINE[key][2]
            lo[0]=-r
            hi[0]=xyz['Ground_B'][0]+r
            if col:
                lo[1],hi[1]=-r,r
            else:
                lo[1]=min(lo[1],xyz['Ground_B'][2],0)
        mid=(hi+lo)*.5
        scale=646/max(hi-lo)
        def pixel(x,y):
            return (405+790*col+scale*(x-mid[0]),512+(-1 if col==0 else 1)*scale*(y-mid[1]))
        def line(points,color='#ff8568'):
            draw.line([pixel(*p) for p in points],color,3)
        def circle(x,y,r):
            line([(x+r*math.cos(t),y+r*math.sin(t)) for t in np.linspace(0,2*math.pi,101)])
        for face in faces[:,:,axes]:
            draw.polygon([pixel(*p) for p in face],fill='#4997a3')
        if key in SOLID:
            r,h=SOLID[key]
            if col:
                circle(0,0,r)
            else:
                bottom=-65 if key=='B01' else -45
                line([(-r,bottom)]+[(r*math.cos(t),h-r+r*math.sin(t)) for t in np.linspace(math.pi,0,61)]+[(r,bottom)])
        if key in LINE:
            a,b,r=LINE[key]
            length,_,z=xyz['Ground_B']
            if col:
                for sign in (-1,1):
                    line([(0,r*sign),(length,r*sign)])
                circle(0,0,r)
                circle(length,0,r)
            else:
                line([(0,0),(length,z)],'#ffda7b')
                line([(0,a),(length,b+z)])
                for x,y,label in [(0,a,a),(length,b+z,b)]:
                    px,py=pixel(x,y)
                    draw.text((px-28,py-42),f'{label:g}',font=font)
        for v in xyz.values():
            x,y=pixel(*v[axes])
            draw.ellipse((x-6,y-6,x+6,y+6),'#ffda7b')
    image.save(path)


def check(key, full):
    root=WORK/key/'V01'
    anchors=json.loads((root/'anchors.json').read_text(encoding='utf8'))
    report={}
    for variant,spec in anchors.items():
        review=root/'Review'/variant
        review.mkdir(parents=True,exist_ok=True)
        for lod,cap in enumerate(LIMIT[key]):
            file=root/'Export'/f'SM_{key}_{variant}_LOD{lod}.glb'
            if not full and not file.exists():
                continue
            stats,xyz,faces=read(file,spec['translation'])
            assert stats['triangles']<=cap
            if not lod:
                overlay(review/'ScaleProxy.png',key,faces,xyz)
            p=faces.reshape(-1,3)
            if key in LINE:
                a,b,r=LINE[key]
                length,_,dz=xyz['Ground_B']
                u=np.clip(p[:,0]/length,0,1)
                err=p[:,2]-u*dz-(a+(b-a)*u)
                stats['max_excess_cm']=float(err.max())
                assert err.max()<=3
                if key=='D01':
                    assert np.max(np.abs(p[:,2].reshape(-1,1)-np.array([79,61])).min(axis=1))<1.7
                    for seg in spec['T01']:
                        angle=math.radians(seg['yaw'])
                        end=np.array(seg['start'])+[seg['span']*math.cos(angle),seg['span']*math.sin(angle),seg['rise']]
                        assert np.linalg.norm(end-seg['end'])<1e-5
                    assert all(a['end']==b['start'] for a,b in zip(spec['T01'],spec['T01'][1:]))
                else:
                    a,b=site(spec['feature'])
                    assert abs(np.linalg.norm((b-a)[:2])-length)<.01 and abs(b[2]-a[2]-dz)<.01
            if key=='A02':
                a,b=site(271)
                theta=math.atan2(*(b-a)[:2][::-1])
                x,y,z=xyz['LogGround']
                offset=[x*math.cos(theta)-y*math.sin(theta),x*math.sin(theta)+y*math.cos(theta),z]
                stats['socket_error_cm']=float(np.linalg.norm((a+b)/2+offset-site(272)[0]))
                assert stats['socket_error_cm']<2
            report[file.name]=stats
            print(file.stem,stats['triangles'],p.min(0).round(2),p.max(0).round(2),stats.get('max_excess_cm',''))
        if full:
            assert (root/'Source'/(variant+'.blend')).stat().st_size>1000
            shots=json.loads((review/'render.json').read_text())
            for angle in ('Side','Rear','Quarter','Crown','Detail'):
                assert shots[angle]['inputs'][key]==report[f'SM_{key}_{variant}_LOD0.glb']['sha256']
                if angle!='Detail':
                    assert shots[angle]['resolution']==[3840,2160]
            for name,data in shots.items():
                with Image.open(review/(name+'.png')) as im:
                    assert list(im.size)==data['resolution']
                    im.verify()
    write_json(root/'dimensions.json',report)


if __name__=='__main__':
    assert len(ROW)==415 and all(r['trail_crc32']=='3f292a33' for r in ROW.values())
    for key in LIMIT:
        check(key,'--full' in sys.argv)
