"""Bake weathering, tangent normals and linear ORM on the original Alpes UV charts."""
from io import BytesIO
from pathlib import Path
import json
import struct
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom

BASE = Path(__file__).resolve().parents[4]/'Assets/Environment/Work'
GROUPS = {
    'houses': ('H01','H02','J04'),
    'street': ('J05','J06'),
    'lift': ('J10','J11'),
    'barrier': ('H06',),
}
CHARTS = {
    'houses': 'stone lime wood slate wood wood stain copper glass glass stain wood wood stone wood steel',
    'street': 'wood wood wood wood steel copper brass lamp leaf leaf leaf flower flower flower earth lime',
    'lift': 'zinc steel rubber steel paint paint stone zinc glass glass vent rubber paint paint iron paint',
    'barrier': 'zinc tape',
}
# Roughness, metallic response, normal weight.
FINISH = dict(stone=(.89,0,1.35),lime=(.85,0,.47),wood=(.77,0,.92),slate=(.68,0,1.06),
              stain=(.59,0,.67),copper=(.58,.56,.38),steel=(.53,.73,.37),brass=(.38,.76,.30),
              glass=(.22,0,.014),lamp=(.33,0,.09),zinc=(.50,.72,.26),leaf=(.70,0,.51),
              flower=(.84,0,.21),earth=(.91,0,.92),rubber=(.85,0,.35),paint=(.37,0,.14),
              vent=(.56,.61,.91),tape=(.55,0,.31),iron=(.73,.43,.55))


def original(key):
    data=(BASE/key/'V01/Export'/f'SM_{key}.glb').read_bytes()
    n=struct.unpack_from('<I',data,12)[0]
    doc=json.loads(data[20:20+n])
    image,=doc['images']
    v=doc['bufferViews'][image['bufferView']]
    start=28+n+v.get('byteOffset',0)
    return np.asarray(Image.open(BytesIO(data[start:start+v['byteLength']])).convert('RGB'))


def chart(rgb,kind,rng):
    h,w=rgb.shape[:2]
    y,x=np.indices((h,w),dtype='f')
    y/=h
    x/=w

    def noise(a,b):
        return zoom(rng.standard_normal((b,a),dtype='f'),(h/b,w/a),order=1)

    rough,metal,weight=FINISH[kind]
    fine=noise(w,h)
    fleck=noise(94,84)
    streak=noise(126,6)
    cloud=noise(9,8)+noise(26,21)*.47
    damp=np.clip(.63*y**4+.23*cloud+.10*fleck,0,1)
    edge=np.exp(-np.minimum(np.minimum(x,1-x),np.minimum(y,1-y))*38)
    lum=rgb.mean(2)
    color=rgb*.80+lum[...,None]*.11
    elevation=lum*.01+fine*.017
    stain=np.zeros_like(lum)
    if kind in ('wood','stain'):
        # Warped fibres, iron run-off marks and sun-bleached surfaces.
        bend=x+.011*noise(5,9)+.005*noise(18,6)
        fibre=np.sin(716*bend+1.3*streak)+np.sin(274*bend+cloud)
        split=np.clip(streak*.57+.29*fine+.42*cloud-1.01,0,1)
        elevation+=.092*fibre-.54*split
        color+= (7*fibre+5*fleck-41*split-13*damp-13*edge)[...,None]
        grey=np.clip(.16*cloud+.20+.1*streak,0,.56)
        color+=grey[...,None]*([126,119,111]-color)
    elif kind in ('stone','lime','slate','earth'):
        stain=np.clip(.32*cloud+.23*fleck+.11*streak+y**5-.68,0,1)
        patina=np.clip(.46*cloud+.44*fleck+.34*fine-1.06,0,1)
        color*=.84 if kind=='lime' else .94
        color+=(7*cloud+6*fleck+4*fine-15*damp-19*patina)[...,None]
        color-=stain[...,None]*[46,39,53]
        elevation+=.036*fleck+.034*fine-.21*patina
        if kind=='slate':
            color+=np.array([-5,0,6])
    elif kind in ('glass','lamp'):
        color*=np.array([.79,.92,1.02])
        color+=(6*cloud-18*edge-9*damp+4*streak)[...,None]
    elif kind in ('steel','zinc','iron','brass','copper','paint','vent'):
        stain=np.clip(.51*cloud+.40*fleck+.26*streak+.27*fine+.34*damp-1.32,0,1)
        if kind=='paint':
            stain*=.47
            color*=np.array([.88,.98,1.])
        color+=(4*cloud+3*streak+4*fleck-14*damp-14*edge)[...,None]
        color+=stain[...,None]*([109,73,48]-color)
        elevation+=.063*streak+.06*fleck+.31*stain
    else:
        color+=(3*cloud+3*fleck-13*damp)[...,None]
    elevation=gaussian_filter(elevation,.88)
    dy,dx=np.gradient(elevation)
    normal=np.stack([-dx*weight,dy*weight,np.ones_like(dx)],axis=2)
    normal/=np.linalg.norm(normal,axis=2,keepdims=True)
    cavity=np.maximum(0,gaussian_filter(elevation,3)-elevation)
    occlusion=1.-.36*cavity-.15*edge-.048*damp
    matte=rough+.04*cloud+.023*fine+.18*stain-.047*damp
    orm=np.stack([occlusion,matte,metal*(1-stain)],2)
    return color.clip(6,239),127.5*(normal+1),255*orm.clip(0,1)


def bake(group,key):
    src=original(key)
    rng=np.random.default_rng(16100+int(key[1:]))
    rows,cols=(2,1) if group=='barrier' else (4,4)
    h,w=src.shape[0]//rows,src.shape[1]//cols
    out=[np.zeros_like(src) for _ in range(3)]
    for i,kind in enumerate(CHARTS[group].split()):
        y,x=i//cols*h,i%cols*w
        area=np.s_[y:y+h,x:x+w]
        for dest,channel in zip(out,chart(src[area].astype('f'),kind,rng)):
            assert np.isfinite(channel).all()
            dest[area]=channel.round().clip(0,255)
    folder=BASE/key/'V02/Textures'
    folder.mkdir(parents=True,exist_ok=True)
    for name,img in zip(('BaseColor','Normal','ORM'),out):
        Image.fromarray(img).save(folder/f'T_{key}_Weathered_{name}.png',compress_level=2)
    assert np.abs(np.linalg.norm(out[1]/127.5-1.,axis=-1)-1.).mean()<.009
    print(key,src.shape,out[0].mean((0,1)).round(1),out[2].mean((0,1)).round(1),flush=True)


if __name__=='__main__':
    for group,keys in GROUPS.items():
        for key in keys:
            bake(group,key)
